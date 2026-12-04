"""Receive the actual SMTP_SSL exchange on loopback with a temporary trusted test CA."""
import email
import os
import queue
import socketserver
import ssl
import threading
from email.policy import default
from unittest.mock import patch
from pilot_acceptance import checked,profile

class Mailbox(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 localhost test mailbox\r\n")
        for raw in self.rfile:
            line=raw.strip()
            verb=line.split(b" ",1)[0].upper()
            if verb==b"EHLO":
                reply=b"250-localhost\r\n250 8BITMIME"
            elif verb==b"DATA":
                self.wfile.write(b"354 End with dot\r\n")
                content=[]
                for chunk in self.rfile:
                    if chunk==b".\r\n": break
                    content.append(chunk[1:] if chunk.startswith(b"..") else chunk)
                self.server.mail.put(email.message_from_bytes(b"".join(content),policy=default))
                reply=b"250 accepted"
            elif verb==b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            elif verb in (b"MAIL",b"RCPT"):
                reply=b"250 ok"
            else:
                reply=b"500 unsupported"
            self.wfile.write(reply+b"\r\n")

def main():
    assert os.environ["PGHOST"]=="127.0.0.1" and os.environ["PGDATABASE"].endswith("_demo")
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(os.environ["REMI_TEST_CERT"],os.environ["REMI_TEST_KEY"])
    with socketserver.TCPServer(("127.0.0.1",0),Mailbox) as receiver:
        receiver.socket=tls.wrap_socket(receiver.socket,server_side=True)
        receiver.mail=queue.Queue()
        worker=threading.Thread(target=receiver.serve_forever,daemon=True)
        worker.start()
        try:
            with patch.dict(os.environ,REMI_SMTP_HOST="127.0.0.1",REMI_SMTP_PORT=str(receiver.server_address[1]),
                            REMI_SMTP_FROM="remi@example.invalid",REMI_SMTP_USER="",SSL_CERT_FILE=os.environ["REMI_TEST_CA"]):
                client,auth=profile("Тест локальной доставки")
                checked(client.post("/api/learn/control/start",json={}))
                before=checked(client.get("/api/learn/control/progress"))
                assert before["history"]
                checked(client.post("/api/account/recovery",json={"email":auth["email"]}))
                letter=receiver.mail.get(timeout=5)
                assert letter["To"]==auth["email"]
                token=letter.get_body().get_content().strip().splitlines()[-1]
                new={"password":auth["password"]+"new","token":token}
                checked(client.post("/api/account/recovery/finish",json=new))
                assert client.get("/api/account/me").status_code==401
                assert client.post("/api/account/recovery/finish",json=new).status_code==400
                checked(client.post("/api/account/login",json={**auth,"password":new["password"]}))
                assert checked(client.get("/api/learn/control/progress"))==before
                print("TLS delivery, one-time recovery, session revocation and original history OK")
        finally:
            receiver.shutdown()
            worker.join()
if __name__=="__main__":
    main()
