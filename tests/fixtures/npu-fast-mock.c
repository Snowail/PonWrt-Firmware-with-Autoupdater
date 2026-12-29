/* Test-only optional fast implementation of the Python fixture's JSON model.
 * Does not open /dev or sysfs, cannot access a real router. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <limits.h>
#include <unistd.h>
#include <sys/stat.h>
#include <errno.h>
#if defined(__has_include)
#if __has_include(<json-c/json.h>)
#include <json-c/json.h>
#define HAVE_JSON_C_HEADER 1
#endif
#endif
#ifndef HAVE_JSON_C_HEADER
struct json_object;
extern struct json_object *json_object_from_file(const char*);
extern struct json_object *json_tokener_parse(const char*);
extern int json_object_to_file(const char*,struct json_object*);
extern int json_object_object_get_ex(const struct json_object*,const char*,struct json_object**);
extern int json_object_object_add(struct json_object*,const char*,struct json_object*);
extern void json_object_object_del(struct json_object*,const char*);
extern const char *json_object_get_string(struct json_object*);
extern int64_t json_object_get_int64(const struct json_object*);
extern int json_object_get_boolean(const struct json_object*);
extern int json_object_get_type(const struct json_object*);
extern struct json_object *json_object_new_int64(int64_t);
extern struct json_object *json_object_new_boolean(int);
extern int json_object_put(struct json_object*);
#endif
static struct json_object *get(struct json_object*q,const char*k){struct json_object*v=NULL;json_object_object_get_ex(q,k,&v);return v;}
static int64_t num(struct json_object*q,const char*k){return json_object_get_int64(get(q,k));}
static int eqs(struct json_object*q,const char*k,const char*s){const char*v=json_object_get_string(get(q,k));return v&&s&&!strcmp(v,s);}
static int jsonfilter(int argc,char**argv){
 char input[8192];size_t n=fread(input,1,sizeof(input)-1,stdin);input[n]=0;
 if(argc<2||strncmp(argv[argc-1],"@.",2))return 1;
 struct json_object*j=json_tokener_parse(input);if(!j)return 0;
 struct json_object*v=get(j,argv[argc-1]+2);
 if(v){
  int t=json_object_get_type(v);if(t==1||t==3||t==6){const char*s=json_object_get_string(v);if(s)puts(s);}
 }
 json_object_put(j);return 0;
}
static int owned_regular(const char*p,int optional){
 struct stat s;
 if(lstat(p,&s))return optional&&errno==ENOENT;
 return S_ISREG(s.st_mode)&&s.st_uid==getuid();
}
static int owned_private_dir(const char*p){
 struct stat s;return !lstat(p,&s)&&S_ISDIR(s.st_mode)&&s.st_uid==getuid()&&(s.st_mode&077)==0;
}
static int devmem(int argc,char**argv){
 const char*fixture=getenv("FIXTURE");char fn[PATH_MAX],line[128],log[PATH_MAX],govpath[PATH_MAX],policy[PATH_MAX],resolved[PATH_MAX];
 if(!fixture||fixture[0]!='/'||strstr(fixture,"..")||(argc!=3&&argc!=4)||!realpath(fixture,resolved)||!owned_private_dir(resolved))return 1;
 fixture=resolved;
 const char*base=strrchr(fixture,'/');if(!base||strncmp(base+1,"tmp",3))return 1;
 if(snprintf(fn,sizeof(fn),"%s/registers",fixture)>=sizeof(fn))return 1;
 if(snprintf(log,sizeof(log),"%s/mmio.log",fixture)>=sizeof(log))return 1;
 if(snprintf(govpath,sizeof(govpath),"%s/policy/scaling_governor",fixture)>=sizeof(govpath))return 1;
 if(snprintf(policy,sizeof(policy),"%s/policy",fixture)>=sizeof(policy))return 1;
 struct stat d;
 if(lstat(policy,&d)||!S_ISDIR(d.st_mode)||d.st_uid!=getuid()||!owned_regular(fn,0)||!owned_regular(govpath,0)||!owned_regular(log,1))return 1;
 struct json_object*q=json_object_from_file(fn);if(!q)return 1;
 FILE*f=fopen(govpath,"r");if(!f){json_object_put(q);return 1;}line[0]=0;fgets(line,sizeof(line),f);fclose(f);line[strcspn(line,"\r\n")]=0;
 if(!strcmp(line,"performance")&&!json_object_get_boolean(get(q,"transition"))){
  const char*k=json_object_get_string(get(q,"pcw_addr"));if(!k){json_object_put(q);return 1;}
  char key[64];snprintf(key,sizeof(key),"%s",k);
  json_object_object_add(q,"transition",json_object_new_boolean(1));
  json_object_object_add(q,key,json_object_new_int64((num(q,key)&0xffffff)|((num(q,"stock")/50)<<24)));
  if(json_object_to_file(fn,q)){json_object_put(q);return 1;}
 }
 char addr[32];snprintf(addr,sizeof(addr),"%s",argv[1]);
 for(char*p=addr;*p;p++)if(*p>='A'&&*p<='F')*p+=(char)('a'-'A');
 f=fopen(log,"a");if(!f){json_object_put(q);return 1;}
 fprintf(f,"%c %s %s\n",argc==4?'W':'R',addr,argc==4?argv[3]:"");fclose(f);
 if(!get(q,addr)){json_object_put(q);return 1;}
 if(argc==4){
  if(eqs(q,"fail_addr",addr)){if(json_object_get_boolean(get(q,"fail_once"))){json_object_object_del(q,"fail_addr");json_object_to_file(fn,q);}json_object_put(q);return 1;}
  json_object_object_add(q,addr,json_object_new_int64(strtoll(argv[3],NULL,16)));
  int rc=json_object_to_file(fn,q);json_object_put(q);return rc?1:0;
 }else if(eqs(q,"bad_read",addr))puts("malformed");
 else printf("0x%llx\n",(unsigned long long)num(q,addr));
 json_object_put(q);return 0;
}
int main(int argc,char**argv){const char*p=strrchr(argv[0],'/');p=p?p+1:argv[0];return !strcmp(p,"jsonfilter")?jsonfilter(argc,argv):devmem(argc,argv);}
