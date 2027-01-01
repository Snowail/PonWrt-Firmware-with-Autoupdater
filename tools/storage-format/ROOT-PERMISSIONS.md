# Newly formatted USB data volume sharing permissions

Graphite's explicit, confirmed partition formatter builds ext4 inode 2 with
UID 0, the actual dedicated locked ponwrtshare GID and mode 02775. It uses
native mke2fs root_owner and root_perms on the same verified, held block
descriptor. Setgid gives newly created directories/files the group while
preserving prior ordinary other-user read/traverse permissions and granting
no other-user write permission.

This is a filesystem creation operation, not a post-mount chmod/chown.
The existing USB parent/diskseq/geometry/mount/fstab/confirmation checks stay
in force. The locked service identity and unique GID/UID are checked before
preview, apply and the worker's irreversible write. The new UUID must differ
from the previous and other observed USB filesystem UUIDs. The worker reads
the exact new superblock UUID and root inode type/UID/GID/mode from the held
descriptor with bounded reads; failed readback is reported as failed rather
than announcing a usable new filesystem.

No changes to existing attached or mounted disks, existing directory trees,
existing fstab rules, mountpoints, extroot, or attached foreign filesystems.
The ext4 root itself carries the metadata across unmount/reconnect/reboot;
there is no delayed hotplug receipt or NAND write. Service GID is resolved
locally, not assumed to be identical across unrelated routers.

FAT32 and exFAT do not store POSIX ownership/mode in each inode. The exact
native format tools mkfs.fat 4.2 and mkfs.exfat 1.4.5 have no such formatter
option. Linux VFAT/exFAT synthesize permissions for the whole mounted
filesystem via UID/GID and file/directory masks. A separately explicit new
mount with uid=0,gid=<verified local GID>,dmask=0002,fmask=0113 yields
directories 0775/files 0664; no setgid storage semantics. Automatically
changing an existing mount rule would broaden access to every file, so this
change does not add or edit these options. The format confirmation explains
the mount-option distinction; ext4 is the format that receives the persistent
sharing-ready root metadata in this change.

The corresponding source and deterministic formatter/readback tests are included in this repository. The newly formatted ext4 volume's ownership and setgid mode are verified from the on-disk root inode before reporting success.
