// ARMv7 lights HAL. Sony's IlluminationService opens these extra devices
// through libLightsJni. Leave Android's standard lights with the SDK driver.
extern void *dlopen(const char *,int), *dlsym(void *,const char *);
extern int strcmp(const char *,const char *), close(int);
extern int open(const char *,int,...), write(int,const void *,unsigned);
extern int rename(const char *,const char *), snprintf(char *,unsigned,const char *,...);
typedef struct { int sec, nsec; } TimeSpec;
extern int clock_gettime(int,TimeSpec *);
extern void *calloc(unsigned,unsigned);
extern void free(void *);

typedef unsigned int u32;
typedef struct { u32 color; int flash, on_ms, off_ms, brightness; } State;
typedef struct Light Light;
struct Light {
    u32 tag,version;
    void *module;
    u32 reserved[12];
    int (*release)(Light *);
    int (*set)(Light *,const State *);
    u32 channel;
};
static const char *names[]={"button_2","button_rgb","theme","pattern_1","pattern_2","pattern_3","audio"};
static int release(Light *light) { free(light); return 0; }

static int set_light(Light *light,const State *state) {
    // Volatile, system-owned storage. Sony's service needs no network permission.
    char path[]="/dev/sp-lights/0", tmp[]="/dev/sp-lights/.0";
    path[sizeof(path)-2]=tmp[sizeof(tmp)-2]='0'+light->channel;
    TimeSpec ts;
    if(clock_gettime(1,&ts))return -1;
    char line[128];
    int n=snprintf(line,sizeof(line),"LED %u %08x %d %d %d %d.%09d\n",
                   light->channel,state->color,state->flash,state->on_ms,state->off_ms,ts.sec,ts.nsec);
    int fd=open(tmp,1|64|512,0644); // O_WRONLY | O_CREAT | O_TRUNC
    if(fd<0)return -1;
    int written=write(fd,line,n);
    close(fd);
    if(written!=n || rename(tmp,path))return -1;
    return 0;
}

void *HMI[128];
static void **base;
static int open_device(void **self,const char *id,void **out) {
    for(unsigned i=0;i<sizeof(names)/sizeof(names[0]);i++) {
        if(strcmp(id,names[i]))continue;
        Light *light=calloc(1,sizeof(*light));
        if(!light)return -12;
        light->tag=0x48574454; // HARDWARE_DEVICE_TAG
        light->module=self;
        light->release=release;
        light->set=set_light;
        light->channel=i+1;
        *out=light;
        return 0;
    }
    int (*start)(void **,const char *,void **)=((void **)base[5])[0];
    return start(base,id,out);
}
static void *methods[]={open_device};
__attribute__((constructor)) static void init(void) {
    void *lib=dlopen("/system/lib/hw/lights.sdk.so",2);
    if(!lib)return;
    base=dlsym(lib,"HMI");
    if(!base)return;
    for(int i=0;i<32;i++)HMI[i]=base[i];
    HMI[5]=methods;
}
