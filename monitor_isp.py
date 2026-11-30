import requests
import json
import time

# ==================== 配置区 ====================
CHECK_URL = "http://dwtu.ruijiadashop.cn/api/Card/loginCard"
SWITCH_URL = "http://dwtu.ruijiadashop.cn/api/Card/这里换成你抓包的切换接口"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.40",
    "Content-Type": "application/json", # 如果抓包是表单提交，改成 application/x-www-form-urlencoded
    # "Cookie": "如果你抓包发现需要Cookie，填在这里",
}

DEVICE_NO = "8682475903"
# ===============================================

def check_and_switch():
    # 1. 查询当前状态
    try:
        # 注意：如果抓包发现 loginCard 是 POST 请求，用 requests.post；如果是 GET，用 requests.get
        payload = {"dev_no": DEVICE_NO} 
        resp = requests.post(CHECK_URL, json=payload, headers=HEADERS, timeout=10)
        data = resp.json()
        
        if data.get("code") != 1:
            print(f"❌ 查询失败: {data.get('msg')}")
            return

        # 提取当前运营商
        current_operator = data["data"]["operator"]
        print(f"[{time.strftime('%H:%M:%S')}] 当前运营商: {current_operator}")

        # 2. 判断是否需要切换
        if current_operator == "联通":
            print("⚠️ 检测到当前为联通网络，开始执行切回移动...")
            
            # 【注意】这里的参数根据你抓包的 Payload 来写！
            # 比如通常会有设备号、要切换的卡号(iccid)或运营商代码
            switch_payload = {
                "dev_no": DEVICE_NO,
                # "iccid": "898608461625D0519464",  # 移动卡的iccid
                # "operator": "yd"                  # 目标运营商
            }
            
            switch_resp = requests.post(SWITCH_URL, json=switch_payload, headers=HEADERS, timeout=15)
            switch_data = switch_resp.json()
            
            if switch_data.get("code") == 1:
                print("✅ 切换移动指令下发成功！")
            else:
                print(f"❌ 切换失败: {switch_data.get('msg')}")
        else:
            print("✅ 当前网络正常（移动），无需操作。")

    except Exception as e:
        print(f"❌ 脚本运行异常: {e}")

if __name__ == "__main__":
    check_and_switch()
