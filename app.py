import os, json, time, threading, queue, subprocess, tempfile, pathlib, base64, hmac, shutil, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DATA = pathlib.Path(os.getenv("RADIO_DATA", "/tmp/vibestation"))
DATA.mkdir(parents=True, exist_ok=True)
PASSWORD = os.getenv("ADMIN_PASSWORD", "")
PORT = int(os.getenv("PORT", "10000"))
LOCK = threading.RLock()
listeners, tracks = set(), []
playing = False
current = "Az adás szünetel"
speech = "Sziasztok! Itt Noémi, és ez a VibeStation! Örülök, hogy ma is velünk vagytok. Helyezkedjetek el kényelmesen, és élvezzétek a zenét!"
next_index = 0
generation = 0
MAX_UPLOAD = 20 * 1024 * 1024
VOICE = shutil.which("espeak-ng") or shutil.which("espeak")

def state():
    with LOCK:
        return dict(playing=playing, current=current, listeners=len(listeners),
                    tracks=[t[0] for t in tracks], voice_available=bool(VOICE))

def encode(src, dest):
    subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y","-i",str(src),
                    "-vn","-ac","1","-ar","44100","-b:a","96k","-write_xing","0","-id3v2_version","0",str(dest)],
                   check=True, timeout=100)

def voice_file(text, path):
    import asyncio
    import edge_tts
    audio = path.with_suffix(".voice.mp3")
    try:
        asyncio.run(edge_tts.Communicate(
            text, "hu-HU-NoemiNeural", rate="-8%"
        ).save(str(audio)))
        encode(audio, path)
    finally:
        audio.unlink(missing_ok=True)


def broadcast(path, runid):
    p = subprocess.Popen(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-re","-i",str(path),
                         "-c:a","copy","-f","mp3","-write_xing","0","-id3v2_version","0","pipe:1"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while True:
            if not playing or generation != runid:
                break
            c = p.stdout.read(1024)
            if not c: break
            with LOCK:
                for q in list(listeners):
                    try: q.put_nowait(c)
                    except queue.Full:
                        listeners.discard(q)
    finally:
        if p.poll() is None: p.terminate()
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired: p.kill(); p.wait()

def loop():
    global current, next_index
    last_run = -1
    while True:
        if not playing:
            time.sleep(.2); continue
        with LOCK:
            runid = generation
            opening = runid != last_run
            last_run = runid
            track = tracks[next_index % len(tracks)] if tracks else None
            if track: next_index += 1
            text = speech if opening or not track else "Most következik: " + track[0] + ". Jó zenehallgatást kíván a VibeStation!"
            current = "Műsorvezető" if VOICE else "Zenei adás"
        try:
            if VOICE:
                with tempfile.TemporaryDirectory(dir=DATA) as d:
                    path = pathlib.Path(d)/"voice.mp3"
                    voice_file(text,path)
                    broadcast(path,runid)
            if not playing or generation != runid: continue
            if track:
                with LOCK: current = track[0]
                broadcast(track[1],runid)
            else:
                with LOCK: current = "Zenei feltöltésre vár"
                for _ in range(3):
                    if not playing or generation != runid: break
                    broadcast(SILENCE,runid)
        except Exception as e:
            print("Broadcast error:",e,flush=True)
            time.sleep(2)

SILENCE = DATA/"silence.mp3"
subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t","5","-b:a","96k","-write_xing","0","-id3v2_version","0",str(SILENCE)],check=True)
threading.Thread(target=loop,daemon=True).start()

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def send(self, code, body, content_type="application/json; charset=utf-8"):
        if isinstance(body,dict): body=json.dumps(body,ensure_ascii=False).encode()
        elif isinstance(body,str): body=body.encode()
        self.send_response(code)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers(); self.wfile.write(body)
    def admin(self):
        if not PASSWORD:
            self.send(503,{"error":"Nincs beállítva az ADMIN_PASSWORD."}); return False
        expected = "Basic "+base64.b64encode(("admin:"+PASSWORD).encode()).decode()
        if hmac.compare_digest(self.headers.get("Authorization",""),expected): return True
        self.send(401,{"error":"Hibás adminisztrátori jelszó."}); return False 

    def do_GET(self):
        p=urllib.parse.urlsplit(self.path).path
        if p=="/":
            self.send(200,pathlib.Path(__file__).with_name("index.html").read_bytes(),"text/html; charset=utf-8")
        elif p in ("/api/state","/health"):
            self.send(200,state())
        elif p=="/stream.mp3":
            q=queue.Queue(maxsize=256)
            with LOCK:
                if not playing: self.send(409,{"error":"Az adás nem fut."}); return
                if len(listeners)>=12: self.send(503,{"error":"A teszt hallgatói limitje betelt."}); return
                listeners.add(q)
            try:
                self.send_response(200)
                self.send_header("Content-Type","audio/mpeg")
                self.send_header("Cache-Control","no-cache, no-store")
                self.send_header("Connection","close")
                self.send_header("X-Accel-Buffering","no")
                self.end_headers()
                self.connection.settimeout(8)
                while playing:
                    with LOCK:
                        if q not in listeners: break
                    try: chunk=q.get(timeout=3)
                    except queue.Empty: continue
                    self.wfile.write(chunk); self.wfile.flush()
            except (OSError,ConnectionError): pass
            finally:
                self.close_connection=True
                with LOCK: listeners.discard(q)
        else: self.send(404,{"error":"Nem található."})

    def do_POST(self):
        global playing, current, generation, speech, next_index
        p=urllib.parse.urlsplit(self.path)
        if p.path not in ("/api/start","/api/stop","/api/upload","/api/speech"):
            self.send(404,{"error":"Nem található."}); return
        if not self.admin(): self.close_connection=True; return
        try: n=int(self.headers.get("Content-Length","0"))
        except ValueError: self.send(400,{"error":"Hibás méret."}); return
        if n<0 or n>MAX_UPLOAD:
            self.close_connection=True; self.send(413,{"error":"Legfeljebb 20 MB."}); return
        if p.path!="/api/upload" and n>4096:
            self.close_connection=True; self.send(413,{"error":"Túl hosszú kérés."}); return
        raw=self.rfile.read(n)
        if p.path=="/api/start":
            with LOCK:
                if not playing: generation+=1; next_index=0; playing=True
            self.send(200,state())
        elif p.path=="/api/stop":
            with LOCK: generation+=1; playing=False; current="Az adás szünetel"; listeners.clear()
            self.send(200,state())
        elif p.path=="/api/speech":
            try: t=json.loads(raw)["text"].strip()
            except Exception: self.send(400,{"error":"Hibás szöveg."}); return
            if not t or len(t)>500: self.send(400,{"error":"Legfeljebb 500 karakter."}); return
            with LOCK: speech=t
            self.send(200,state())

        else:
            name=urllib.parse.parse_qs(p.query).get("name",["Zeneszám"])[0]
            name=pathlib.Path(name).stem[:100]
            with LOCK:
                if len(tracks)>=20: self.send(409,{"error":"Legfeljebb 20 zeneszám."}); return
            try:
                with tempfile.TemporaryDirectory(dir=DATA) as d:
                    src=pathlib.Path(d)/"input"; src.write_bytes(raw)
                    fd,dest=tempfile.mkstemp(suffix=".mp3",dir=DATA); os.close(fd)
                    try: encode(src,pathlib.Path(dest))
                    except Exception: pathlib.Path(dest).unlink(missing_ok=True); raise
                with LOCK: tracks.append((name,pathlib.Path(dest)))
                self.send(200,state())
            except Exception: self.send(400,{"error":"A hangfájl nem olvasható vagy túl hosszú."})
if __name__=="__main__":
    print(f"VibeStation listening on {PORT}",flush=True)
    ThreadingHTTPServer(("0.0.0.0",PORT),Handler).serve_forever()  
