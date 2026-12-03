/* Lồng giam cho code không tin cậy khi máy chủ không có Docker — bản C của jail.sh (cùng cách cô lập), nhanh hơn vì
 * dựng lồng bằng system call thay vì hơn chục lần gọi mount/unshare/prlimit (~3 ms thay vì ~45 ms mỗi lần chạy; một
 * lượt chấm chạy code vài trăm lần). src/sandbox/jail.py biên dịch tệp này lần đầu dùng; không biên dịch được thì
 * dùng jail.sh.
 *
 * jail WORK NPROC cmd args...
 *   1. unshare user + mount + net + pid; ánh xạ uid/gid hiện tại thành 0 trong namespace mới.
 *   2. Con (tiến trình số 1 của namespace PID): gốc mới trên tmpfs chỉ có /usr, /bin, /lib*, /sbin (chỉ đọc), /dev
 *      tối thiểu, /proc riêng, /tmp trống, WORK ở /work; pivot_root rồi gỡ gốc cũ.
 *   3. Cháu: user namespace lồng bên trong với uid/gid 65534 (mount ở trên bị khóa, không còn quyền root), giới hạn
 *      số tiến trình và kích thước file, chạy lệnh trong /work.
 * Mã thoát = của lệnh (128 + số tín hiệu khi bị tín hiệu dừng); lỗi dựng lồng: 125 và stderr "doantn-jail: ...". */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

static void die(const char *what) {
  fprintf(stderr, "doantn-jail: %s: %s\n", what, strerror(errno));
  _exit(125);
}

static void write_file(const char *path, const char *text) {
  int fd = open(path, O_WRONLY);
  if (fd < 0 || write(fd, text, strlen(text)) < 0) die(path);
  close(fd);
}

static void map_self(unsigned inner_uid, unsigned inner_gid, unsigned outer_uid, unsigned outer_gid) {
  char buf[64];
  write_file("/proc/self/setgroups", "deny");
  snprintf(buf, sizeof buf, "%u %u 1", inner_uid, outer_uid);
  write_file("/proc/self/uid_map", buf);
  snprintf(buf, sizeof buf, "%u %u 1", inner_gid, outer_gid);
  write_file("/proc/self/gid_map", buf);
}

static int status_code(int st) { return WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st); }

static void bind_ro(const char *src, const char *dst) {
  struct stat sb;
  if (lstat(src, &sb) != 0) return;
  if (S_ISLNK(sb.st_mode)) {  /* /bin -> usr/bin (usr hợp nhất) */
    char link[256];
    ssize_t n = readlink(src, link, sizeof link - 1);
    if (n < 0) die("readlink");
    link[n] = 0;
    if (symlink(link, dst) != 0) die("symlink");
    return;
  }
  if (!S_ISDIR(sb.st_mode)) return;
  if (mkdir(dst, 0755) != 0) die("mkdir");
  if (mount(src, dst, NULL, MS_BIND | MS_REC, NULL) != 0) die("bind");
  mount(NULL, dst, NULL, MS_BIND | MS_REMOUNT | MS_RDONLY | MS_REC, NULL); /* không được thì vẫn chạy (như jail.sh) */
}

static void dev_node(const char *root, const char *name) {
  char src[64], dst[512];
  snprintf(src, sizeof src, "/dev/%s", name);
  snprintf(dst, sizeof dst, "%s/dev/%s", root, name);
  int fd = open(dst, O_CREAT | O_WRONLY, 0666);
  if (fd < 0) die("dev");
  close(fd);
  if (mount(src, dst, NULL, MS_BIND, NULL) != 0) die("dev bind");
}

static const char *pick_root(const char *work) {
  static const char *cands[] = {"/mnt", "/media", "/srv", "/opt", "/var/tmp", NULL};
  for (int i = 0; cands[i]; i++) {
    size_t n = strlen(cands[i]);
    struct stat sb;
    if (strncmp(work, cands[i], n) == 0 && (work[n] == '/' || work[n] == 0)) continue;
    if (lstat(cands[i], &sb) == 0 && S_ISDIR(sb.st_mode)) return cands[i];
  }
  errno = ENOENT;
  die("không có thư mục để dựng gốc mới");
  return NULL;
}

static void build_root(const char *work) {
  const char *r = pick_root(work);
  char p[512];
  if (mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) != 0) die("private");
  if (mount("none", r, "tmpfs", 0, "size=8m,mode=755") != 0) die("tmpfs");
  static const char *sys_dirs[] = {"usr", "bin", "lib", "lib64", "lib32", "libx32", "sbin", NULL};
  for (int i = 0; sys_dirs[i]; i++) {
    char src[64];
    snprintf(src, sizeof src, "/%s", sys_dirs[i]);
    snprintf(p, sizeof p, "%s/%s", r, sys_dirs[i]);
    bind_ro(src, p);
  }
  static const char *dirs[] = {"work", "dev", "tmp", "proc", ".old", NULL};
  for (int i = 0; dirs[i]; i++) {
    snprintf(p, sizeof p, "%s/%s", r, dirs[i]);
    if (mkdir(p, i == 2 ? 01777 : 0755) != 0) die("mkdir");
  }
  snprintf(p, sizeof p, "%s/work", r);
  if (mount(work, p, NULL, MS_BIND, NULL) != 0) die("work");
  static const char *devs[] = {"null", "zero", "urandom", "random", NULL};
  for (int i = 0; devs[i]; i++) dev_node(r, devs[i]);
  static const char *links[][2] = {{"/proc/self/fd", "fd"}, {"/proc/self/fd/0", "stdin"},
                                   {"/proc/self/fd/1", "stdout"}, {"/proc/self/fd/2", "stderr"}};
  for (int i = 0; i < 4; i++) {
    snprintf(p, sizeof p, "%s/dev/%s", r, links[i][1]);
    if (symlink(links[i][0], p) != 0) die("symlink");
  }
  snprintf(p, sizeof p, "%s/tmp", r);
  if (mount("none", p, "tmpfs", 0, "size=16m,mode=1777") != 0) die("tmp");
  snprintf(p, sizeof p, "%s/proc", r);
  if (mount("proc", p, "proc", 0, NULL) != 0) die("proc");
  if (chdir(r) != 0) die("chdir");
  if (syscall(SYS_pivot_root, ".", ".old") != 0) die("pivot_root");
  if (umount2("/.old", MNT_DETACH) != 0) die("umount");
  rmdir("/.old");
  if (chdir("/work") != 0) die("chdir work");
}

int main(int argc, char **argv) {
  if (argc < 4) {
    fprintf(stderr, "doantn-jail: dùng: jail WORK NPROC cmd...\n");
    return 125;
  }
  const char *work = argv[1];
  long nproc = atol(argv[2]);
  uid_t uid = geteuid();
  gid_t gid = getegid();
  if (unshare(CLONE_NEWUSER | CLONE_NEWNS | CLONE_NEWNET | CLONE_NEWPID) != 0) die("unshare");
  map_self(0, 0, uid, gid);
  pid_t init = fork();
  if (init < 0) die("fork");
  if (init == 0) {  /* tiến trình số 1 của namespace PID */
    prctl(PR_SET_PDEATHSIG, SIGKILL);  /* bên gọi bị giết (quá giờ) → cả lồng chết theo */
    build_root(work);
    pid_t child = fork();
    if (child < 0) die("fork");
    if (child == 0) {
      if (unshare(CLONE_NEWUSER) != 0) die("unshare inner");
      map_self(65534, 65534, 0, 0);
      struct rlimit rl = {(rlim_t)nproc, (rlim_t)nproc};
      if (setrlimit(RLIMIT_NPROC, &rl) != 0) die("nproc");
      struct rlimit fs;
      if (getrlimit(RLIMIT_FSIZE, &fs) == 0 && fs.rlim_max == RLIM_INFINITY) {  /* bên gọi đã chặt hơn: giữ */
        struct rlimit cap = {64L << 20, 64L << 20};
        setrlimit(RLIMIT_FSIZE, &cap);
      }
      execvp(argv[3], argv + 3);
      die(argv[3]);
    }
    int st;
    while (waitpid(child, &st, 0) < 0)
      if (errno != EINTR) die("wait");
    _exit(status_code(st));
  }
  int st;
  while (waitpid(init, &st, 0) < 0)
    if (errno != EINTR) die("wait");
  return status_code(st);
}
