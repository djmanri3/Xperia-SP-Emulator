// ARM EABI relay for the guest's /dev/fuse. Operates entirely in guest RAM.
// The only network endpoint is the Goldfish gateway, with a per-boot ticket.
typedef unsigned char byte;
typedef unsigned long word;
static inline long call(int n, word a, word b, word c, word d, word e, word f) {
    register word r0 asm("r0")=a, r1 asm("r1")=b, r2 asm("r2")=c;
    register word r3 asm("r3")=d, r4 asm("r4")=e, r5 asm("r5")=f, r7 asm("r7")=n;
    asm volatile("svc 0" : "+r"(r0) : "r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5),"r"(r7) : "memory","cc");
    return r0;
}
static word buf[35000];

static char opts[]="fd=9,rootmode=40000,user_id=0,group_id=0,allow_other,default_permissions,max_read=131072";
static int transfer(int op,int fd,void *data,word size){
    byte *ptr=data;
    while(size){
        long n=call(op,fd,(word)ptr,size,0,0,0);
        if(n==-4)continue;
        if(n<=0)return -1;
        size-=n; ptr+=n;
    }
    return 0;
}
void _start(void){
    byte ticket[35];
    byte addr[16]={2,0,0,0,10,0,2,2};
    int one=1;
    if(transfer(3,0,ticket,sizeof ticket))goto fail;
    // Bit 0 is read-only. Bit 1 selects the removable volume on API 18.
    const char *mountpoint=(ticket[2]&2)?"/storage/removable/sdcard1":"/storage/sdcard0";
    addr[2]=ticket[0];addr[3]=ticket[1];
    int sock=call(281,2,1,0,0,0,0);
    if(sock<0 || sock==9 || call(283,sock,(word)addr,16,0,0,0))goto fail;
    call(294,sock,6,1,(word)&one,4,0);
    if(transfer(4,sock,ticket+3,32))goto fail;
    int fd=call(5,(word)"/dev/fuse",2,0,0,0,0);
    if(fd<0 || call(63,fd,9,0,0,0,0)!=9)goto fail;
    if(fd!=9)call(6,fd,0,0,0,0,0);
    long status=call(21,(word)"microSD",(word)mountpoint,(word)"fuse",14|(ticket[2]&1),(word)opts,0);
    if(transfer(4,sock,&status,4) || status)goto fail;
    for(;;){
        long n=call(3,9,(word)buf,sizeof buf,0,0,0);
        if(n==-4 || n==-2)continue;
        if(n==-19)goto fail; // already unmounted, leave the original card alone
        if(n<40 || transfer(4,sock,buf,n))break;
        if(buf[1]==2 || buf[1]==42)continue; // FORGET has no response
        if(transfer(3,sock,buf,4) || buf[0]<16 || buf[0]>sizeof buf)break;
        if(transfer(3,sock,buf+1,buf[0]-4))break;
        long sent=call(4,9,(word)buf,buf[0],0,0,0);
        if(sent<0 && sent!=-2)break;
    }
    call(52,(word)mountpoint,2,0,0,0,0);
fail:
    call(1,1,0,0,0,0,0);
    __builtin_unreachable();
}
