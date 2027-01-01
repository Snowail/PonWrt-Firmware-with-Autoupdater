/* SPDX-License-Identifier: MIT
 * PADI-only observation: one tagged probe, no temporary network interface.
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <sys/stat.h>
#include <linux/if_ether.h>
#include <linux/filter.h>
#include <linux/if_packet.h>
#include <net/if.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/random.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#define DEV "pon0"
static uint16_t get16(const unsigned char *p) { return (uint16_t)(p[0]<<8|p[1]); }
static void put16(unsigned char *p,unsigned n) { p[0]=n>>8;p[1]=n; }
static long long now(void) {
 struct timespec t;
 if(clock_gettime(CLOCK_MONOTONIC,&t)) return -1;
 return (long long)t.tv_sec*1000+t.tv_nsec/1000000;
}
static int match(const unsigned char *b,size_t n,int vid,int auxvid,const unsigned char *mac,const unsigned char *tag) {
 if(n<20||memcmp(b,mac,6)||!memcmp(b+6,mac,6)||(b[6]&1)) return 0;
 size_t p=14;
 unsigned proto=get16(b+12);
 if(proto==ETH_P_8021Q) { if(n<24||(get16(b+14)&4095)!=vid||auxvid>=0) return 0; proto=get16(b+16);p=18; }
 else if(auxvid!=vid) return 0;
 if(proto!=ETH_P_PPP_DISC||n<p+6||b[p]!=0x11||b[p+1]!=0x07||get16(b+p+2)!=0) return 0;
 size_t end=p+6+get16(b+p+4);if(end>n) return 0;
 int found=0;
 for(p+=6;p+4<=end;) {
  unsigned ty=get16(b+p),len=get16(b+p+2);p+=4;
  if(p+len>end) return 0;
  if(ty==0x0103) { if(found||len!=8||memcmp(b+p,tag,8)) return 0;found=1; }
  p+=len;
 }
 return found&&p==end;
}
/* The probe never changes interfaces. Recheck the current VLAN inventory just
 * before transmit; administrative or bridge layouts remain outside this tool. */
static int eligible(int vid) {
 struct stat st;
 if(lstat("/sys/class/net/pon0/master",&st)==0||errno!=ENOENT) return 0;
 FILE *f=fopen("/proc/net/vlan/config","r");if(!f)return 0;
 char line[256];int ok=1;
 while(fgets(line,sizeof line,f)) {
  char dev[64],lower[64];unsigned id;
  if(sscanf(line," %63[^|]| %u | %63s",dev,&id,lower)==3&&!strcmp(lower,DEV)&&id==(unsigned)vid) {ok=0;break;}
 }
 if(ferror(f))ok=0;
 fclose(f);return ok;
}
int main(int argc,char **argv) {
 char *end;unsigned char mac[6],tag[8],b[96]={0};
 if(argc!=2||!argv[1][0]) return 2;
 for(const char *p=argv[1];*p;p++) if(*p<'0'||*p>'9') return 2;
 long vid=strtol(argv[1],&end,10);if(*end||vid<1||vid>4094) return 2;
 int fd=socket(AF_PACKET,SOCK_RAW|SOCK_CLOEXEC,htons(ETH_P_ALL));if(fd<0)return 2;
 struct ifreq req={0};strncpy(req.ifr_name,DEV,IFNAMSIZ-1);
 if(ioctl(fd,SIOCGIFHWADDR,&req)||req.ifr_hwaddr.sa_family!=1)goto fail;
 memcpy(mac,req.ifr_hwaddr.sa_data,6);
 if(ioctl(fd,SIOCGIFFLAGS,&req)||!(req.ifr_flags&IFF_UP)||!(req.ifr_flags&IFF_RUNNING))goto fail;
 unsigned idx=if_nametoindex(DEV);if(!idx||getrandom(tag,sizeof tag,0)!=(ssize_t)sizeof tag)goto fail;
 int one=1;if(setsockopt(fd,SOL_PACKET,PACKET_AUXDATA,&one,sizeof one))goto fail;
 /* Filter in the kernel rather than delivering bulk PON payload to CPU. */
 struct sock_filter ins[]={
  BPF_STMT(BPF_LD|BPF_H|BPF_ABS,12),
  BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,ETH_P_PPP_DISC,0,2),
  BPF_STMT(BPF_LD|BPF_B|BPF_ABS,15),
  BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,0x07,5,6),
  BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,ETH_P_8021Q,0,5),
  BPF_STMT(BPF_LD|BPF_H|BPF_ABS,16),
  BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,ETH_P_PPP_DISC,0,3),
  BPF_STMT(BPF_LD|BPF_B|BPF_ABS,19),
  BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,0x07,0,1),
  BPF_STMT(BPF_RET|BPF_K,2048),
  BPF_STMT(BPF_RET|BPF_K,0)
 };
 struct sock_fprog prog={(unsigned short)(sizeof ins/sizeof ins[0]),ins};
 if(setsockopt(fd,SOL_SOCKET,SO_ATTACH_FILTER,&prog,sizeof prog))goto fail;
 struct sockaddr_ll ll={.sll_family=AF_PACKET,.sll_protocol=htons(ETH_P_ALL),.sll_ifindex=(int)idx};
 if(bind(fd,(struct sockaddr*)&ll,sizeof ll))goto fail;
 memset(b,255,6);memcpy(b+6,mac,6);put16(b+12,ETH_P_8021Q);put16(b+14,(unsigned)vid);put16(b+16,ETH_P_PPP_DISC);
 b[18]=0x11;b[19]=0x09;put16(b+22,16);put16(b+24,0x0101);put16(b+26,0);put16(b+28,0x0103);put16(b+30,8);memcpy(b+32,tag,8);
 ll.sll_protocol=htons(ETH_P_8021Q);ll.sll_halen=6;memset(ll.sll_addr,255,6);
 long long deadline=now();if(deadline<0)goto fail;deadline+=1200;
 if(!eligible((int)vid)) {close(fd);return 3;}
 if(sendto(fd,b,60,0,(struct sockaddr*)&ll,sizeof ll)!=60)goto fail;
 int found=0;
 for(;;) {
  long long t=now();if(t<0)goto fail;if(t>=deadline)break;
  struct pollfd pf={fd,POLLIN,0};int ready=poll(&pf,1,(int)(deadline-t));
  if(ready<0&&errno==EINTR)continue;
  if(ready<0)goto fail;
  if(!ready)break;
  if(!(pf.revents&POLLIN))goto fail;
  unsigned char frame[2048],control[CMSG_SPACE(sizeof(struct tpacket_auxdata))];
  struct sockaddr_ll from;struct iovec iov={frame,sizeof frame};
  struct msghdr msg={.msg_name=&from,.msg_namelen=sizeof from,.msg_iov=&iov,.msg_iovlen=1,.msg_control=control,.msg_controllen=sizeof control};
  ssize_t n=recvmsg(fd,&msg,MSG_DONTWAIT);
  if(n<0&&(errno==EINTR||errno==EAGAIN))continue;
  if(n<0)goto fail;
  if(from.sll_pkttype==PACKET_OUTGOING||msg.msg_flags&(MSG_TRUNC|MSG_CTRUNC))continue;
  int auxvid=-1;
  for(struct cmsghdr *c=CMSG_FIRSTHDR(&msg);c;c=CMSG_NXTHDR(&msg,c)) {
   if(c->cmsg_level==SOL_PACKET&&c->cmsg_type==PACKET_AUXDATA&&c->cmsg_len>=CMSG_LEN(sizeof(struct tpacket_auxdata))) {
    struct tpacket_auxdata aux;memcpy(&aux,CMSG_DATA(c),sizeof aux);
    if(aux.tp_status&TP_STATUS_VLAN_VALID) {
     if((aux.tp_status&TP_STATUS_VLAN_TPID_VALID)&&aux.tp_vlan_tpid!=ETH_P_8021Q)auxvid=4095;
     else auxvid=aux.tp_vlan_tci&4095;
    }
   }
  }
  if(match(frame,(size_t)n,(int)vid,auxvid,mac,tag))found=1;
 }
 close(fd);return found?0:1;
fail:close(fd);return 2;
}
