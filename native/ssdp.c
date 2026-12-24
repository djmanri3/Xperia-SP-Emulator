// Freestanding ARM EABI helper in /data/local/tmp. No Android framework hooks.
// Each fixed-size input record holds a type byte and one bounded SSDP reply.
typedef unsigned char byte;
typedef unsigned long word;
static inline long call(int n, word a, word b, word c, word d, word e, word f) {
    register word r0 asm("r0")=a, r1 asm("r1")=b, r2 asm("r2")=c;
    register word r3 asm("r3")=d, r4 asm("r4")=e, r5 asm("r5")=f, r7 asm("r7")=n;
    asm volatile("svc 0" : "+r"(r0) : "r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5),"r"(r7) : "memory","cc");
    return r0;
}
static byte replies[16][1024],request[2048],peer[16];
static int sockets[16],sizes[16];
static int endpoint(int last, int port) {
    byte addr[16]={2,0,port>>8,port,10,0,2,last};
    int fd=call(281,2,2,0,0,0,0);
    if(fd<0 || call(282,fd,(word)addr,16,0,0,0)) return -1;
    return fd;
}
static int contains(const char *text, int len) {
    for(int i=0;i<len;i++){
        int j=0;
        while(i+j<len && text[j] && request[i+j]==text[j]) j++;
        if(!text[j]) return 1;
    }
    return 0;
}
void _start(void) {
    int listener=endpoint(16,19190), count=0;
    if(listener<0) goto stop;
    for(;count<16;count++){
        byte *row=replies[count];
        int n=call(3,0,(word)row,1024,0,0,0);
        if(n==0) break;
        if(n!=1024) goto stop;
        sockets[count]=endpoint(16+count,1900);
        if(sockets[count]<0) goto stop;
        while(sizes[count]<1023 && row[1+sizes[count]]) sizes[count]++;
    }
    for(;;){
        int len=16;
        int n=call(292,listener,(word)request,sizeof request,0,(word)peer,(word)&len);
        if(n<0) break;
        if(peer[4]!=10 || peer[5]!=0 || peer[6]!=2 || peer[7]!=15 || !contains("M-SEARCH * HTTP/1.1",n)) continue;
        for(int i=0;i<count;i++){
            if(!contains(replies[i][0]?"device:MediaRenderer:":"device:MediaServer:",n) && !contains("ssdp:all",n)) continue;
            call(290,sockets[i],(word)(replies[i]+1),sizes[i],0,(word)peer,16);
        }
    }
stop:
    call(1,1,0,0,0,0,0);
    __builtin_unreachable();
}
