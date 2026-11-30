import requests
import time
import urllib3
import json

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 【关键修改】改回了你抓包里的 http 协议
URL = "http://dwtu.ruijiadashop.cn/api/equipment/dosimSwitch3"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 16; 2211133C Build/BP2A.250605.031.A3; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/156.0.8078.81 Mobile Safari/537.36 XWEB/1560057 MicroMessenger/8.0.80.3220",
    "Content-Type": "application/json",
    "X-Requested-With": "com.tencent.mm",
    "Referer": "http://dwtu.ruijiadashop.cn/index.html",
    "Origin": "http://dwtu.ruijiadashop.cn",
}

# 再次尝试用旧的 sign，替换最新的时间戳
payload = {
    "operator": "lt", # 故意切回联通测试
    "dev_no": "8682475903",
    "time": int(time.time() * 1000), # 用当前最新时间
    "nonce": "1662e017fdeb4d3cb8bb907aed953976", # 之前抓的旧 nonce
    "sign": "BF06EB11424F8E450DDA9505B2D849B2"   # 之前抓的旧 sign
}

print(f"[{time.strftime('%H:%M:%S')}] 发送载荷:", json.dumps(payload))
try:
    resp = requests.post(URL, json=payload, headers=HEADERS, timeout=10)
    print("服务器返回:", resp.text)
except Exception as e:
    print("请求异常:", e)
