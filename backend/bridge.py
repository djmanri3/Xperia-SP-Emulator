"""Low-latency input and display service inside the isolated emulator namespace."""
import asyncio, socket, os, time, io, struct, subprocess, threading
from pathlib import Path
from fastapi import FastAPI,WebSocket,WebSocketDisconnect,Response
from PIL import Image
import uvicorn

app=FastAPI()
token=Path('/tmp/.emulator_console_auth_token')
class Console:
    def __init__(self):
        self.sock=socket.create_connection(('127.0.0.1',5554),2)
        self.stream=self.sock.makefile('rb')
        self.reply()
        self.command('auth '+token.read_text().strip())
    def reply(self):
        for _ in range(32):
            line=self.stream.readline(1024)
            if line.strip()==b'OK': return
            if not line or line.startswith(b'KO'): raise OSError('Consola no disponible')
        raise OSError('Respuesta inesperada')
    def command(self,line):
        self.sock.sendall((line+'\n').encode())
        self.reply()
    def close(self):
        self.stream.close()
        self.sock.close()

def event(b):
    slot=int(b['slot'])
    if not 0<=slot<=9: raise ValueError()
    phase=b['phase']
    x=max(0,min(719,int(b['x'])))
    y=max(0,min(1279,int(b['y'])))
    seq=[f'3:47:{slot}']
    if phase=='down':
        # Linux filters unchanged ABS values. Android 4.1 clears its slot on UP.
        seq.extend(['3:58:0','3:48:0',f'3:57:{slot+1}',f'3:53:{x^1}',f'3:54:{y^1}'])
    if phase=='up': seq.extend(['3:58:0','3:48:0','3:57:-1'])
    elif phase in ('move','down'): seq.extend([f'3:53:{x}',f'3:54:{y}','3:48:8','3:58:100'])
    else: raise ValueError()
    return 'event send '+' '.join(seq)+' 0:0:0'

@app.websocket('/touch')
async def touch(ws:WebSocket):
    await ws.accept()
    con=None
    slots=set()
    try:
        while True:
            b=await ws.receive_json()
            if b.get('phase')=='power':
                line='event send 1:116:1 0:0:0 1:116:0 0:0:0'
            else: line=event(b)
            if not con: con=await asyncio.to_thread(Console)
            await asyncio.to_thread(con.command,line)
            if b['phase']=='down': slots.add(b['slot'])
            if b['phase']=='up': slots.discard(b['slot'])
    except (WebSocketDisconnect,OSError,ValueError,KeyError): pass
    finally:
        if con:
            try:
                for slot in slots: con.command(f'event send 3:47:{slot} 3:58:0 3:48:0 3:57:-1 0:0:0')
            except OSError: pass
            con.close()

if __name__=='__main__':
    Path('/ipc/io.sock').unlink(missing_ok=True)
    uvicorn.run(app,uds='/ipc/io.sock',access_log=False,ws_max_size=2048)
