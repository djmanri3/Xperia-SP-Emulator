import socket,threading,time,struct
from collections import deque

class Mixer:
    def __init__(self):
        self.queue=deque(maxlen=32)
        self.ready=threading.Condition()
        self.packets=0
        self.last=0
        self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1',0x5253))
        threading.Thread(target=self.read,daemon=True).start()

    def read(self):
        while True:
            data,(_,port)=self.sock.recvfrom(65536)
            if 0<len(data)<=60000 and len(data)%4==0:
                self.packets+=1
                if data.count(0)!=len(data): self.last=time.monotonic()
                packet=struct.pack("<HH",port,len(data))+data
                with self.ready:
                    self.queue.append(packet)
                    self.ready.notify()

    def drain(self,timeout=0):
        with self.ready:
            self.ready.wait_for(lambda: bool(self.queue),timeout)
            data=b"".join(self.queue)
            self.queue.clear()
            return data

if __name__=='__main__':
    m=Mixer()
    while True:
        time.sleep(2)
        if m.packets: print(m.packets,m.last,flush=True)
