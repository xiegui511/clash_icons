import requests
import json
import time
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ==================== 配置区 ====================
CHECK_URL = "https://dwtu.ruijiadashop.cn/api/Card/loginCard"

# 【盲猜接口】如果不对，请换成你抓包得到的真实地址
SWITCH_URL = "https://dwtu.ruijiadashop.cn/api/Card/changeCard" 

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/111.0.5563.116 Mobile Safari/537.36 MicroMessenger/8.0.40.2420",
    "Content-Type": "application/json",
}

DEVICE_NO = "8682475903"
# 从你发的JSON里提取的移动卡ICCID
MOBILE_ICCID = "898608461625D0519464" 
# ===============================================

def check_and_switch():
    try:
        # 1. 查询
        payload = {"dev_no": DEVICE_NO} 
        resp = requests.post(CHECK_URL, json=payload, headers=HEADERS, timeout=10, verify=False)
        data = resp.json()
        
        current_operator = data.get("data", {}).get("operator", "")
        print(f"[{time.strftime('%H:%M:%S')}] 当前运营商: {current_operator}")

        # 2. 如果变成了联通，执行切换
        if current_operator == "联通":
            print("⚠️ 检测到联通，正在尝试切回移动...")
            
            # 【盲猜参数】一般接口需要传设备号和要切过去的ICCID
            switch_payload = {
                "dev_no": DEVICE_NO,
                "iccid": MOBILE_ICCID
            }
            
            switch_resp = requests.post(SWITCH_URL, json=switch_payload, headers=HEADERS, timeout=15, verify=False)
            print(f"切换接口返回: {switch_resp.text}")
            
        else:
            print("✅ 当前是移动，无需操作。")

    except Exception as e:
        print(f"❌ 脚本异常: {e}")

if __name__ == "__main__":
    check_and_switch()
