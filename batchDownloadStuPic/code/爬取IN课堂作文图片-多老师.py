import os, re, time, requests, json
import pandas as pd  # 新增：用于读取Excel
from concurrent.futures import ThreadPoolExecutor, as_completed

# ============================================================
# 配置区域
# ============================================================
# Excel账号表路径（请修改为你实际的文件路径）
ACCOUNT_EXCEL_PATH = r"C:\Users\62440\Downloads\老师账号表.xlsx"

SAVE_DIR    = r"C:\Users\62440\Downloads\作文图片备份"
MAX_WORKERS = 5          # 并发下载线程数
# 学期列表（留空=全部学期，或指定如 ["2025_down","2025_up"]）
TARGET_PERIODS = []
# ============================================================

BASE_URL = "https://www.zuowenpigai.com/smart"
os.makedirs(SAVE_DIR, exist_ok=True)

def safe_name(s):
    return re.sub(r'[\\/:*?"<>|\s]', '_', s).strip('_')

def fix_url(url):
    """确保使用HTTPS，否则浏览器/requests可能拦截"""
    if url and url.startswith("http://"):
        return "https://" + url[7:]
    return url

# ── 新增：从Excel读取账号列表 ───────────────────────────────────
def load_accounts_from_excel(excel_path):
    """
    从Excel读取账号信息，返回列表：
    [
        ("卫京晶", "18511477728", "123456"),
        ("杨珖", "13811563052", "123456"),
        ...
    ]
    """
    df = pd.read_excel(excel_path, dtype={"登录账号": str})  # 确保账号按字符串读取
    accounts = []
    for _, row in df.iterrows():
        name = str(row["老师姓名"]).strip()
        username = str(row["登录账号"]).strip()
        password = str(row["账号密码"]).strip()
        if name and username and password:
            accounts.append((username, password, name))
    return accounts

# ── 新增：初始化session函数 ───────────────────────────────────
def init_session():
    """初始化请求session，避免多账号复用同一session"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json;charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Origin": "https://www.zuowenpigai.com",
        "Referer": "https://www.zuowenpigai.com/portal/homeWork",
    })
    return session

# ── 新增：单个账号处理函数 ───────────────────────────────────
def process_single_account(username, password, user_fullname):
    """处理单个账号的登录、数据获取、图片下载逻辑"""
    # 1. 初始化独立session
    session = init_session()
    
    # 2. 登录当前账号
    print(f"\n{'='*60}")
    print(f"开始处理账号：{username}（{user_fullname}）")
    print("正在登录...")
    try:
        r = session.post(
            f"{BASE_URL}/ums/sso/login",
            params={"loginName": username, "password": password}
        )
        data = r.json()
        assert data["code"] == 200, f"登录失败: {data}"
        token = data["data"]["token"]
        session.headers.update({"Authorization": f"Bearer {token}"})
        print(f"✓ 登录成功（{user_fullname}）")
    except Exception as e:
        print(f"❌ 登录失败（{user_fullname}）: {str(e)}")
        return

    # 3. 获取学期列表（原有逻辑，无修改）
    r = session.post(f"{BASE_URL}/hms/homework/getSemester")
    semesters = r.json()["data"]
    print(f"✓ 共 {len(semesters)} 个学期: {list(semesters.keys())}")

    if TARGET_PERIODS:
        periods = [(k,v) for k,v in semesters.items() if v in TARGET_PERIODS]
    else:
        periods = list(semesters.items())
    print(f"  将处理学期: {[k for k,v in periods]}")

    # 4. 获取所有作业（原有逻辑，无修改）
    all_homeworks = []
    for sem_name, sem_code in periods:
        print(f"\n📚 学期: {sem_name} ({sem_code})")
        page = 1
        while True:
            r = session.post(
                f"{BASE_URL}/hms/homework/list",
                params={"pageNum": page, "pageSize": 20, "rector": "false"},
                json={"period": sem_code, "title": "", "vclassId": "", "teacherId": ""}
            )
            d = r.json()["data"]
            items = d.get("list", [])
            if not items:
                break
            for hw in items:
                for hl in hw.get("homeworkList", []):
                    all_homeworks.append({
                        "semester": sem_name,
                        "hw_title": hw["title"],
                        "homework_id": hl["homeworkId"],
                        "class_id": hl["classId"],
                        "class_name": hl["className"],
                        "submit_count": hw.get("submitCount", 0),
                    })
            print(f"  第{page}页: {len(items)} 个作业")
            if page >= d["totalPage"]:
                break
            page += 1
            time.sleep(0.2)

    print(f"\n✓ 共找到 {len(all_homeworks)} 个作业班级组合")

    # 5. 获取所有学生作业ID（原有逻辑，无修改）
    all_students = []
    for hw in all_homeworks:
        if hw["submit_count"] == 0:
            print(f"  跳过(无提交): {hw['hw_title']} - {hw['class_name']}")
            continue

        r = session.post(
            f"{BASE_URL}/hms/homework/class/detail",
            params={"homeworkId": hw["homework_id"], "classId": hw["class_id"]}
        )
        d = r.json().get("data", {})
        students = d.get("studentHomeworkList", [])
        valid = 0
        for stu in students:
            if stu.get("status") in ("finish", "remark"):
                all_students.append({
                    "semester": hw["semester"],
                    "hw_title": hw["hw_title"],
                    "class_name": hw["class_name"],
                    "stu_name": stu["name"],
                    "student_homework_id": stu["studentHomeworkId"],
                    "score": stu.get("score", ""),
                })
                valid += 1
        print(f"  {hw['hw_title']} - {hw['class_name']}: {len(students)} 人，有效 {valid} 人")
        time.sleep(0.3)

    print(f"\n✓ 共 {len(all_students)} 名学生需要下载")

    # 6. 获取图片URL并下载（核心修改：目录添加用户姓名）
    img_session = requests.Session()
    img_session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www.zuowenpigai.com/",
    })

    def get_and_download(stu):
        try:
            r = session.get(
                f"{BASE_URL}/hms/student/particular/{stu['student_homework_id']}",
                timeout=15
            )
            d = r.json()
            img_list = d.get("imageList", [])
            if not img_list:
                img_list = d.get("data", {}).get("imageList", [])

            if not img_list:
                return 0, "无图片"

            # 核心修改：目录结构增加用户姓名层级
            folder = os.path.join(
                SAVE_DIR,
                safe_name(user_fullname),  # 新增：用户姓名目录
                safe_name(stu["semester"]),
                safe_name(stu["hw_title"])
            )
            os.makedirs(folder, exist_ok=True)

            saved = 0
            for i, url in enumerate(img_list, 1):
                url = fix_url(url)
                suffix = chr(64 + i)
                fname = safe_name(f"{stu['stu_name']}_{suffix}") + ".jpg"
                fpath = os.path.join(folder, fname)

                if os.path.exists(fpath) and os.path.getsize(fpath) > 1000:
                    saved += 1
                    continue
                try:
                    ir = img_session.get(url, timeout=30)
                    if ir.status_code == 200 and len(ir.content) > 500:
                        with open(fpath, "wb") as f:
                            f.write(ir.content)
                        saved += 1
                    else:
                        print(f"    ✗ 下载失败 {fname}: HTTP {ir.status_code}")
                except Exception as e:
                    print(f"    ✗ 下载异常 {fname}: {e}")

            return saved, None
        except Exception as e:
            return 0, str(e)[:60]

    # 7. 并发下载（原有逻辑，无修改）
    total_img = 0
    total_skip = 0
    done = 0

    print(f"开始下载，共 {len(all_students)} 名学生，{MAX_WORKERS} 线程并发...\n")

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futures = {ex.submit(get_and_download, stu): stu for stu in all_students}
        for fut in as_completed(futures):
            stu = futures[fut]
            done += 1
            n, reason = fut.result()
            if reason:
                if reason != "无图片":
                    print(f"  [{done}/{len(all_students)}] {stu['hw_title']} - {stu['stu_name']}: ⚠ {reason}")
                total_skip += 1
            else:
                print(f"  [{done}/{len(all_students)}] {stu['hw_title']} - {stu['stu_name']}: ✓ {n}张")
                total_img += n

    print(f"\n{'='*50}")
    print(f"✓ {user_fullname} 账号处理完成！共下载 {total_img} 张图片")
    print(f"  无图片学生: {total_skip} 人")
    print(f"  保存位置: {os.path.abspath(SAVE_DIR)}\\{safe_name(user_fullname)}")
    print(f"  目录结构: 保存目录 / {user_fullname} / 学期 / 作业名 / 学生姓名_A.jpg")

# ── 主程序：从Excel读取账号并循环处理 ───────────────────────────
if __name__ == "__main__":
    # 先安装pandas和openpyxl（如果没装）
    try:
        import pandas
    except ImportError:
        print("正在安装依赖：pandas openpyxl...")
        os.system("pip install pandas openpyxl")
        import pandas

    # 从Excel读取账号
    print(f"正在从Excel读取账号：{ACCOUNT_EXCEL_PATH}")
    accounts = load_accounts_from_excel(ACCOUNT_EXCEL_PATH)
    print(f"✓ 共读取到 {len(accounts)} 个有效账号")

    # 逐个处理账号
    for account in accounts:
        username, password, user_fullname = account
        process_single_account(username, password, user_fullname)
        time.sleep(1)  # 账号间延迟，避免被拦截

    print(f"\n{'='*60}")
    print("✅ 所有账号处理完成！")
    print(f"最终文件保存根目录：{os.path.abspath(SAVE_DIR)}")