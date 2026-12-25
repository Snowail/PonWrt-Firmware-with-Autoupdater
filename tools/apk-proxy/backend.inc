/* SPDX-License-Identifier: GPL-2.0-only
 * Opt-in PonWrt shared proxy for HTTP(S) APK transport. The APK parser and
 * signature verification still consume the returned stream unchanged.
 */
#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/wait.h>
#include <unistd.h>

#ifndef PONWRT_PROXY_FILE
#define PONWRT_PROXY_FILE "/etc/ponwrt-update.proxy"
#endif
#ifndef PONWRT_CURL
#define PONWRT_CURL "/usr/bin/curl"
#endif

static struct apk_out *ponwrt_proxy_out;
static int ponwrt_proxy_timeout = 60;

/* A proxy is configuration data, never shell code or a command argument. */
static int ponwrt_read_proxy(char proxy[1024])
{
	FILE *f = fopen(PONWRT_PROXY_FILE, "r");
	size_t n;
	if (!f) return errno == ENOENT ? 0 : -errno;
	if (!fgets(proxy, 1024, f)) { fclose(f); return 0; }
	n = strlen(proxy);
	if (n == 1023 && proxy[n-1] != '\n') { fclose(f); return -EINVAL; }
	fclose(f);
	proxy[strcspn(proxy, "\r\n")] = 0;
	if (!proxy[0]) return 0;
	for (size_t i = 0; proxy[i]; i++)
		if ((unsigned char)proxy[i] <= 32 || (unsigned char)proxy[i] == 127) return -EINVAL;
	if (strncmp(proxy, "http://", 7) && strncmp(proxy, "https://", 8) &&
	    strncmp(proxy, "socks4://", 9) && strncmp(proxy, "socks4a://", 10) &&
	    strncmp(proxy, "socks5://", 9) && strncmp(proxy, "socks5h://", 10))
		return -EINVAL;
	return 1;
}

static int ponwrt_curl_result(int code, int status)
{
	if (status >= 400 && status <= 599) return uclient_http_error(status);
	switch (code) {
	case 0: return status == 200 || status == 206 ? 0 : -EIO;
	case 5: case 6: return -EHOSTUNREACH;
	case 7: return -ECONNREFUSED;
	case 23: return -ENOSPC;
	case 28: return -ETIMEDOUT;
	case 51: case 60: case 77: return -APKE_TLS_SERVER_CERT_UNTRUSTED;
	case 63: return -EFBIG;
	default: return -EIO;
	}
}

/* The completely downloaded, unlinked file makes direct fallback safe before
 * exposing any bytes to APK. Reserve space for APK's subsequent cached copy.
 * The child has no credentials in argv and dies if its APK parent is killed.
 */
static int ponwrt_curl_attempt(int fd, const char *url, const char *proxy,
                              unsigned long long limit)
{
	char sec[16], total[16], size[32], status_buf[16] = {0};
	int st[2], w, code, status = 0;
	ssize_t count, used = 0;
	pid_t parent = getpid(), child;
	int seconds = ponwrt_proxy_timeout > 0 ? ponwrt_proxy_timeout : 60;
	if (seconds > 180) seconds = 180;
	snprintf(sec, sizeof sec, "%d", seconds);
	snprintf(total, sizeof total, "%d", seconds * 10 < 180 ? 180 : seconds * 10);
	snprintf(size, sizeof size, "%llu", limit);
	if (ftruncate(fd, 0) || lseek(fd, 0, SEEK_SET) < 0) return -errno;
	if (pipe2(st, O_CLOEXEC)) return -errno;
	child = fork();
	if (child < 0) { int r = -errno; close(st[0]); close(st[1]); return r; }
	if (child == 0) {
		struct rlimit rl = { limit, limit };
		(void) prctl(PR_SET_PDEATHSIG, SIGTERM);
		if (getppid() != parent) _exit(125);
		close(st[0]);
		if (dup2(fd, STDOUT_FILENO) < 0 || dup2(st[1], STDERR_FILENO) < 0) _exit(125);
		if (fd > STDERR_FILENO) close(fd);
		if (st[1] > STDERR_FILENO) close(st[1]);
		if (setrlimit(RLIMIT_FSIZE, &rl)) _exit(125);
		/* curl -q is deliberately first: no ~/.curlrc overrides. */
		if (setenv("http_proxy", proxy ? proxy : "", 1) ||
		    setenv("https_proxy", proxy ? proxy : "", 1) ||
		    setenv("HTTP_PROXY", proxy ? proxy : "", 1) ||
		    setenv("HTTPS_PROXY", proxy ? proxy : "", 1) ||
		    setenv("all_proxy", "", 1) || setenv("ALL_PROXY", "", 1) ||
		    setenv("no_proxy", "", 1) || setenv("NO_PROXY", "", 1)) _exit(125);
		char *const argv[] = {
			PONWRT_CURL, "-q", "--silent", "--fail", "--location", "--max-redirs", "5",
			"--proto", "=http,https", "--proto-redir", "=https",
			"--noproxy", proxy ? "" : "*",
			"--connect-timeout", sec, "--speed-limit", "1", "--speed-time", sec,
			"--max-time", total, "--max-filesize", size,
			"--write-out", "%{stderr}%{http_code}",
			"--output", "-", "--url", (char *)url, NULL
		};
		execv(PONWRT_CURL, argv);
		_exit(127);
	}
	close(st[1]);
	while (used < (ssize_t)sizeof(status_buf)-1) {
		count = read(st[0], status_buf + used, sizeof(status_buf)-1-used);
		if (count < 0 && errno == EINTR) continue;
		if (count <= 0) break;
		used += count;
	}
	close(st[0]);
	while (waitpid(child, &w, 0) < 0) { if (errno != EINTR) return -errno; }
	if (used == 3 && status_buf[0]>='0' && status_buf[0]<='9' &&
	    status_buf[1]>='0' && status_buf[1]<='9' && status_buf[2]>='0' && status_buf[2]<='9')
		status = atoi(status_buf);
	code = WIFEXITED(w) ? WEXITSTATUS(w) : 1;
	if (WIFSIGNALED(w) && WTERMSIG(w) == SIGXFSZ) return -EFBIG;
	return ponwrt_curl_result(code, status);
}

static int ponwrt_proxy_download(const char *url, const char *proxy)
{
	char path[] = "/tmp/ponwrt-apk-XXXXXX";
	struct statvfs v;
	struct stat st;
	unsigned long long space, limit;
	int fd = mkstemp(path), r;
	if (fd < 0) return -errno;
	if (unlink(path)) { r = -errno; close(fd); return r; }
	if (fcntl(fd, F_SETFD, FD_CLOEXEC) < 0 || fstatvfs(fd, &v)) { r = -errno; close(fd); return r; }
	space = (unsigned long long)v.f_bavail * v.f_frsize;
	if (space <= 16ULL * 1024 * 1024) { close(fd); return -ENOSPC; }
	limit = (space - 16ULL * 1024 * 1024) / 2;
	r = ponwrt_curl_attempt(fd, url, proxy, limit);
	if (r) {
		if (ponwrt_proxy_out) apk_warn(ponwrt_proxy_out, "Configured download proxy failed; retrying directly");
		r = ponwrt_curl_attempt(fd, url, NULL, limit);
	}
	if (!r && (fstat(fd, &st) || st.st_size <= 0 || lseek(fd, 0, SEEK_SET) < 0)) r = -EIO;
	if (r) { close(fd); return r; }
	return fd;
}
