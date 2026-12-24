import socket,threading,time,struct
from collections import deque

class Mixer:
    def __init__(self):
        self.queue=deque(maxlen=32)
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
                self.queue.append(struct.pack("<HH",port,len(data))+data)

    def drain(self):
        out=bytearray()
        while self.queue: out.extend(self.queue.popleft())
        return bytes(out)

if __name__=='__main__':
    m=Mixer()
    while True:
        time.sleep(2)
        if m.packets: print(m.packets,m.last,flush=True)
