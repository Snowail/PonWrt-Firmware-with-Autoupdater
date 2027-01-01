/* SPDX-License-Identifier: MIT */
#define _GNU_SOURCE
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <sys/xattr.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

static int component(const char *p)
{
    size_t n = strlen(p);
    if (!n || n > 48 || !isalnum((unsigned char)*p)) return 0;
    for (; *p; ++p)
        if (!isalnum((unsigned char)*p) && *p != '.' && *p != '_' && *p != '-') return 0;
    return 1;
}

static int no_acl(int fd, const char *name)
{
    return fgetxattr(fd, name, NULL, 0) < 0 && errno == ENODATA;
}

int main(int argc, char **argv)
{
    const char *bases[] = {"/tmp/ponwrt-share-smb/volume", "/tmp/ponwrt-share-ftp/volume"};
    struct stat st, cur;
    struct statfs fs;
    char path[122], *part, *next, *end;
    unsigned long group;
    int fd = -1, child, rc = 1;
    dev_t dev;
    mode_t mode;
    if (argc != 3 || geteuid() != 0) return 1;
    errno = 0;
    group = strtoul(argv[2], &end, 10);
    if (errno || !*argv[2] || *end || group < 32768 || group >= 65534) return 1;
    for (size_t i = 0; i < sizeof(bases)/sizeof(bases[0]); ++i) {
        size_t n = strlen(bases[i]);
        if (!strncmp(argv[1], bases[i], n) && (!argv[1][n] || argv[1][n] == '/')) {
            const char *rel = argv[1] + n;
            if (*rel == '/') ++rel;
            if (strlen(rel) > 120 || (*rel && rel[strlen(rel)-1] == '/')) return 1;
            strcpy(path, rel);
            fd = open(bases[i], O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
            break;
        }
    }
    if (fd < 0 || fstat(fd, &st) || fstatfs(fd, &fs) || (unsigned long)fs.f_type != 0xef53) goto out;
    dev = st.st_dev;
    for (part = path; *part; part = next) {
        next = strchr(part, '/');
        if (next) *next++ = '\0'; else next = part+strlen(part);
        if (!component(part)) goto out;
        child = openat(fd, part, O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        if (child < 0) goto out;
        close(fd); fd = child;
        if (fstat(fd, &st) || st.st_dev != dev) goto out;
        if (*next == '/') goto out;
    }
    /* Refuse permissions with any existing ACL, special mode or owner/group
     * other than root. Do not expand an ACL mask, recurse, or change owner. */
    if (fstat(fd,&st) || st.st_dev != dev || !S_ISDIR(st.st_mode) ||
        st.st_uid || (st.st_gid && st.st_gid != group) ||
        (st.st_mode & 07000) || (st.st_mode & 0700) != 0700 ||
        !no_acl(fd,"system.posix_acl_access") || !no_acl(fd,"system.posix_acl_default")) goto out;
    mode = st.st_mode & 0777;
    if (fchown(fd, (uid_t)-1, (gid_t)group)) goto out;
    if (!fchmod(fd, mode | 0070) && !fstat(fd,&cur) &&
        cur.st_uid == 0 && cur.st_gid == group &&
        (cur.st_mode & 0777) == (mode | 0070)) { rc = 0; goto out; }
    /* Failure rollback is bound to the original open inode. */
    (void)fchown(fd, (uid_t)-1, st.st_gid);
    (void)fchmod(fd, mode);
out:
    if (fd >= 0) close(fd);
    return rc;
}
