from flask import Flask, request, jsonify, send_file
from PIL import Image, ImageDraw, ImageFont
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
import os
import time
import httpx
import json
import base64
from Crypto.Cipher import AES
from google.protobuf import json_format
from proto import FreeFire_pb2, main_pb2, AccountPersonalShow_pb2

app = Flask(__name__)
executor = ThreadPoolExecutor(max_workers=10)

MAIN_KEY = base64.b64decode('WWcmdGMlREV1aDYlWmNeOA==')
MAIN_IV = base64.b64decode('Nm95WkRyMjJFM3ljaGpNJQ==')
RELEASEVERSION = "OB51"
USERAGENT = "Dalvik/2.1.0 (Linux; U; Android 13; CPH2095 Build/RKQ1.211119.001)"
SUPPORTED_REGIONS = {"IND", "BR", "US", "SAC", "NA", "SG", "RU", "ID", "TW", "VN", "TH", "ME", "PK", "CIS", "BD", "EUROPE"}
MAIN_API_KEY = "0x99Xapi"

def pad(text: bytes) -> bytes:
    padding_length = AES.block_size - (len(text) % AES.block_size)
    return text + bytes([padding_length] * padding_length)

def aes_cbc_encrypt(key: bytes, iv: bytes, plaintext: bytes) -> bytes:
    aes = AES.new(key, AES.MODE_CBC, iv)
    return aes.encrypt(pad(plaintext))

def json_to_proto_sync(json_data: str, proto_message):
    json_format.ParseDict(json.loads(json_data), proto_message)
    return proto_message.SerializeToString()

def decode_protobuf(encoded_data: bytes, message_type):
    instance = message_type()
    instance.ParseFromString(encoded_data)
    return json.loads(json_format.MessageToJson(instance))

def get_account_credentials(region: str) -> str:
    r = region.upper()
    if r == "IND":
        return "uid=3959796107&password=642AECAE83EA5A3578B4FD40FF56FA281D33F0DAFE1A25B90A01595BE501E4D2"
    elif r in {"BR", "US", "SAC", "NA"}:
        return "uid=3978687748&password=9C22CD3ED0E9781167583B815F53EB36AB9C560098324EF8DCD514B61A4146D7"
    else:
        return "uid=4236070853&password=5F8C65D041652C8A728452BFC6115792DBFBB80D1D0BF70BF0FF72900DF78E78"

def generate_jwt_token_sync(region: str):
    account = get_account_credentials(region)
    url = "https://ffmconnect.live.gop.garenanow.com/oauth/guest/token/grant"

    payload = (
        f"{account}&response_type=token&client_type=2"
        "&client_secret=2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
        "&client_id=100067"
    )
    headers = {
        'User-Agent': USERAGENT,
        'Connection': "Keep-Alive",
        'Accept-Encoding': "gzip",
        'Content-Type': "application/x-www-form-urlencoded"
    }

    with httpx.Client(timeout=15.0) as client:
        resp = client.post(url, data=payload, headers=headers)
        data = resp.json()

    body = json.dumps({
        "open_id": data.get("open_id"),
        "open_id_type": "4",
        "login_token": data.get("access_token"),
        "orign_platform_type": "4"
    })

    login_req = FreeFire_pb2.LoginReq()
    proto_bytes = json_to_proto_sync(body, login_req)
    payload_enc = aes_cbc_encrypt(MAIN_KEY, MAIN_IV, proto_bytes)

    url = "https://loginbp.ggblueshark.com/MajorLogin"
    headers = {
        'User-Agent': USERAGENT,
        'Connection': "Keep-Alive",
        'Accept-Encoding': "gzip",
        'Content-Type': "application/octet-stream",
        'X-Unity-Version': "2018.4.11f1",
        'X-GA': "v1 1",
        'ReleaseVersion': RELEASEVERSION
    }

    with httpx.Client(timeout=15.0) as client:
        resp = client.post(url, data=payload_enc, headers=headers)
        login_res = decode_protobuf(resp.content, FreeFire_pb2.LoginRes)

    return {
        'token': f"Bearer {login_res.get('token', '')}",
        'region': login_res.get('lockRegion', ''),
        'server_url': login_res.get('serverUrl', '')
    }

def fetch_and_process_image(url, size=None):
    try:
        r = httpx.get(url, timeout=10)
        img = Image.open(BytesIO(r.content)).convert("RGBA")
        if size:
            img = img.resize(size)
        return img
    except:
        return None

@app.route("/out")
def out():
    uid = request.args.get("uid")
    region = request.args.get("region")
    key = request.args.get("key")

    if key != MAIN_API_KEY:
        return jsonify({"error": "API Key Error"}), 403

    token_info = generate_jwt_token_sync(region)
    server = token_info["server_url"]
    token = token_info["token"]

    body = json_to_proto_sync(json.dumps({"a": uid, "b": "7"}), main_pb2.GetPlayerPersonalShow())
    payload_enc = aes_cbc_encrypt(MAIN_KEY, MAIN_IV, body)

    headers = {
        "Authorization": token,
        "Content-Type": "application/octet-stream",
        "User-Agent": USERAGENT
    }

    with httpx.Client(timeout=15) as client:
        resp = client.post(server + "/GetPlayerPersonalShow", data=payload_enc, headers=headers)
        data = decode_protobuf(resp.content, AccountPersonalShow_pb2.AccountPersonalShowInfo)

    bg = fetch_and_process_image("https://iili.io/F0yOX6B.png", (1024, 1024))

    # ------- كتابة اسمك GTX HAMZA على الصورة -------
    draw = ImageDraw.Draw(bg)
    try:
        font = ImageFont.truetype("arial.ttf", 60)
    except:
        font = ImageFont.load_default()

    draw.text((40, 30), "GTX HAMZA", fill=(255, 255, 255, 255), font=font)

    img_io = BytesIO()
    bg.save(img_io, format="PNG")
    img_io.seek(0)

    return send_file(img_io, mimetype="image/png")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)