// API 16 virtual station for the single wired Goldfish link.
// Android's own WifiStateMachine, DHCP client and ConnectivityService manage IP.
typedef unsigned size_t;
extern int strcmp(const char*,const char*),strncmp(const char*,const char*,size_t);
extern size_t strlen(const char*);
extern void *memcpy(void*,const void*,size_t);
extern int usleep(unsigned),pthread_mutex_lock(int*),pthread_mutex_unlock(int*);
#define AP "02:00:00:00:02:02"
#define SSID "Xperia-Bridge"
static int loaded,started,associated,lock;
static unsigned first,last;
static const char *events[64];
static int equal(const char *a,const char *b){return !strcmp(a,b);}
static int prefix(const char *a,const char *b){return !strncmp(a,b,strlen(b));}
static int copy(char *out,unsigned cap,const char *s){
    if(!cap)return 0;
    unsigned n=strlen(s); if(n>=cap)n=cap-1;
    memcpy(out,s,n);out[n]=0;return n;
}
static void emit(const char *s){
    pthread_mutex_lock(&lock);
    if(last-first<64)events[last++%64]=s;
    pthread_mutex_unlock(&lock);
}
static void associate(void){
    if(associated||!started)return;
    associated=1;
    emit("CTRL-EVENT-STATE-CHANGE id=0 state=5 BSSID=" AP " SSID=" SSID);
    emit("CTRL-EVENT-STATE-CHANGE id=0 state=9 BSSID=" AP " SSID=" SSID);
    emit("CTRL-EVENT-CONNECTED - Connection to " AP " completed [id=0 id_str=]");
}
static void disconnect_station(void){
    if(!associated)return;
    associated=0;
    emit("CTRL-EVENT-DISCONNECTED bssid=" AP " reason=3 locally_generated=1");
    emit("CTRL-EVENT-STATE-CHANGE id=0 state=0 BSSID=" AP);
}
int is_wifi_driver_loaded(void){return loaded;}
int wifi_load_driver(void){loaded=1;return 0;}
int wifi_unload_driver(void){loaded=0;return 0;}
int wifi_start_supplicant(int p2p){started=1;associated=0;first=last=0;return 0;}
int wifi_stop_supplicant(void){started=0;associated=0;return 0;}
int wifi_connect_to_supplicant(const char *iface){return started&&equal(iface,"eth0")?0:-1;}
void wifi_close_supplicant_connection(const char *iface){}
int wifi_wait_for_event(const char *iface,char *buf,size_t cap){
    for(;;){
        pthread_mutex_lock(&lock);
        const char *s=first!=last?events[first++%64]:0;
        pthread_mutex_unlock(&lock);
        if(s)return copy(buf,cap,s);
        if(!started)return copy(buf,cap,"CTRL-EVENT-TERMINATING - stopped");
        usleep(30000);
    }
}
int wifi_command(const char *iface,const char *cmd,char *buf,size_t *len){
    if(!equal(iface,"eth0"))return -1;
    const char *s="OK";
    if(equal(cmd,"PING"))s="PONG";
    else if(equal(cmd,"LIST_NETWORKS"))s="network id / ssid / bssid / flags\n0\t" SSID "\t" AP "\t[CURRENT]\n";
    else if(equal(cmd,"GET_NETWORK 0 ssid"))s="\"" SSID "\"";
    else if(equal(cmd,"GET_NETWORK 0 bssid"))s=AP;
    else if(equal(cmd,"GET_NETWORK 0 key_mgmt"))s="NONE";
    else if(equal(cmd,"GET_NETWORK 0 priority"))s="1";
    else if(prefix(cmd,"GET_NETWORK ")||equal(cmd,"ADD_NETWORK"))return -1;
    else if(equal(cmd,"DRIVER MACADDR"))s="Macaddr = 52:54:00:12:34:56";
    else if(equal(cmd,"DRIVER GETBAND"))s="Band 0";
    else if(equal(cmd,"STATUS"))s=associated?"bssid=" AP "\nfreq=2412\nssid=" SSID "\nid=0\nmode=station\nkey_mgmt=NONE\nwpa_state=COMPLETED\naddress=52:54:00:12:34:56\n":"wpa_state=DISCONNECTED\n";
    else if(equal(cmd,"SCAN_RESULTS"))s="bssid / frequency / signal level / flags / ssid\n" AP "\t2412\t-45\t[ESS]\t" SSID "\n";
    else if(equal(cmd,"SIGNAL_POLL"))s="RSSI=-45\nLINKSPEED=54\nNOISE=-95\nFREQUENCY=2412\n";
    else if(equal(cmd,"SCAN"))emit("CTRL-EVENT-SCAN-RESULTS");
    else if(equal(cmd,"RECONNECT")||equal(cmd,"REASSOCIATE")||equal(cmd,"SELECT_NETWORK 0"))associate();
    else if(equal(cmd,"DISCONNECT")||equal(cmd,"DISABLE_NETWORK 0"))disconnect_station();
    else if(equal(cmd,"TERMINATE")){disconnect_station();wifi_stop_supplicant();}
    else if(equal(cmd,"DRIVER START"))emit("CTRL-EVENT-STATE-CHANGE id=-1 state=2");
    else if(equal(cmd,"DRIVER STOP")){disconnect_station();emit("CTRL-EVENT-STATE-CHANGE id=-1 state=1");}
    else if(prefix(cmd,"P2P_")||prefix(cmd,"WPS_"))return -1;
    *len=copy(buf,*len,s);
    return 0;
}
