// C5303 default output HAL (32-bit ABI). Sony moved open_output_stream
// from offset 0x70 in 12.0.A.1.257 to 0x6c in 12.1.A.1.205.
#ifndef OUTPUT_SLOT
#define OUTPUT_SLOT 28
#endif
// Forward the guest's own stereo signed PCM to the isolated Goldfish gateway.
typedef unsigned int u32;
typedef struct { u32 tag,version; const char *id,*name,*author; void **methods; void *dso; u32 reserved[25]; } Module;
extern void *dlopen(const char*,int);
extern void *dlsym(void*,const char*);
extern int socket(int,int,int);
extern int sendto(int,const void*,unsigned,int,const void*,unsigned);
static int (*open_output)(void*,int,int,int,void*,void***);
// Goldfish's default output sleeps for a full block *after* mixing. Instead
// maintain a sample deadline on the guest monotonic clock for each stream.
typedef struct { int sec, nsec; } TimeSpec;
extern int clock_gettime(int,TimeSpec*),usleep(unsigned);
extern int pthread_mutex_lock(int*),pthread_mutex_unlock(int*);
static int guard;
typedef struct { void *stream; u32 next, remainder; int fd; } Pace;
static Pace clocks[8];
static u32 now_us(void) {
    TimeSpec ts;
    clock_gettime(1,&ts);
    return (u32)ts.sec*1000000u+(u32)ts.nsec/1000u;
}
static Pace *channel(void *stream) {
    pthread_mutex_lock(&guard);
    Pace *p=0;
    for(int i=0;i<8;i++){
        if(clocks[i].stream==stream){p=&clocks[i];break;}
        if(!clocks[i].stream)p=&clocks[i];
    }
    if(p && !p->stream){
        p->stream=stream;
        p->fd=socket(2,2,0);
        p->next=now_us();
    }
    pthread_mutex_unlock(&guard);
    return p;
}
static void pace(Pace *p,unsigned bytes) {
    // HAL frames are 4 bytes, 44100 frames/s. The fractional microseconds
    // are carried into the next write. Signed differences tolerate wrap.
    u32 t=now_us();
    int delta=(int)(p->next-t);
    if(delta < -150000 || delta > 100000){
        p->next=t; p->remainder=0;
    }
    u32 units=bytes*2500u+p->remainder;
    p->next+=units/441u;
    p->remainder=units%441u;
    int wait=(int)(p->next-now_us());
    if(wait>0)usleep((unsigned)wait);
}

static int output(void *stream,const void *data,unsigned bytes) {
    static const unsigned char addr[16]={2,0,0x52,0x53,10,0,2,2};
    // Distinct UDP source ports keep simultaneous audio outputs independent.
    Pace *p=channel(stream);
    if(!p) return -19;
    int fd=p->fd;
    if(fd>=0 && bytes<=60000) sendto(fd,data,bytes,0x40,addr,sizeof(addr));
    pace(p,bytes);
    return bytes;
}
static int stream_open(void *device,int handle,int flags,int devices,void *config,void ***stream) {
    int r=open_output(device,handle,flags,devices,config,stream);
    if(!r && *stream) {
        (*stream)[16]=output;
    }
    return r;
}
static int init(Module *self,const char *name,void ***device) {
    void *lib=dlopen("/system/lib/hw/audio.primary.default.so",2);
    Module *base=lib?dlsym(lib,"HMI"):0;
    if(!base) return -19;
    int (*start)(Module*,const char*,void***)=base->methods[0];
    int r=start(base,name,device);
    if(!r) {
        open_output=(*device)[OUTPUT_SLOT];
        (*device)[OUTPUT_SLOT]=stream_open;
    }
    return r;
}
static void *methods[]={init};
Module HMI={0x48574d54,0x01000001,"audio","Goldfish PCM","Xperia SP Lab",methods,0,{0}};
