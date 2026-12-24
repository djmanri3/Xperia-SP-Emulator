// Adapt AOSP's API 16 allocation device to the Xperia SP's additional alloc slot.
extern void *dlopen(const char*,int);
extern void *dlsym(void*,const char*);
extern void *calloc(unsigned,unsigned);
extern void free(void*);
void *HMI[128];
static void **base;
static int release(void **dev){
    void **real=dev[20];
    int (*close)(void**)=real[15];
    free(dev);
    return close(real);
}
static int alloc(void **dev,int w,int h,int fmt,int use,void *out,void *stride){
    void **real=dev[20];
    int (*fn)(void**,int,int,int,int,void*,void*)=real[16];
    return fn(real,w,h,fmt,use,out,stride);
}
static int drop(void **dev,void *handle){
    void **real=dev[20];
    int (*fn)(void**,void*)=real[17];
    return fn(real,handle);
}
static int open_device(void **self,const char *id,void ***out){
    if(!base)return -19;
    int (*start)(void**,const char*,void***)=((void**)base[5])[0];
    int r=start(base,id,out);
    if(!r && id[0]=='g' && id[1]=='p'){
        void **real=*out;
        void **dev=calloc(21,sizeof(void*));
        if(!dev)return -12;
        for(int i=0;i<15;i++)dev[i]=real[i];
        dev[15]=release;dev[16]=alloc;dev[17]=alloc;dev[18]=drop;dev[20]=real;
        *out=dev;
    }
    return r;
}
static void *methods[]={open_device};
__attribute__((constructor)) static void init(void){
    void *lib=dlopen("/system/lib/hw/gralloc.sdk.so",2);
    if(!lib)return;
    base=dlsym(lib,"HMI");
    if(!base)return;
    for(int i=0;i<44;i++)HMI[i]=base[i];
    HMI[5]=methods;
}
