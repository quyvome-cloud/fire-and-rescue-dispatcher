import json
import pandas as pd
import datetime
import os
import re
import sys
import unicodedata
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.common.keys import Keys
import time
from pathlib import Path
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_COLOR_INDEX
from docx.oxml.ns import qn
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Side, Font
from openpyxl.cell.rich_text import CellRichText, TextBlock, InlineFont
from bs4 import BeautifulSoup

# ════════════════════════════════════════════════════════════════════
#  SƠ ĐỒ DỮ LIỆU  (gốc dự án = thư mục chứa 1-input, 2-script, 3-output)
#
#  1-input/   ĐẦU VÀO
#      account.txt                          tài khoản đăng nhập các đơn vị          (chỉ ĐỌC)
#      weekly_schedule_YYYY.MM.DD.xlsx      lịch trực tuần; chỉ ghi NGÀY BẮT ĐẦU, tuần = 7 ngày
#                                           (chọn file có tuần chứa hôm nay)         (chỉ ĐỌC)
#      processed_data/                      dữ liệu đã xử lý từ đầu vào - script ghi và đọc lại ở lần chạy sau
#          daily_entry_data.xlsx            dữ liệu cần nhập lên hệ thống theo ngày cho người phụ trách
#                                             tab "people"        : ai trực vị trí nào mỗi ngày (+ người trực 114)
#                                             tab "phone_numbers" : tên - số điện thoại
#                                           (giữ nguyên các tuần cũ -> đừng xoá nếu muốn giữ lịch sử)
#          filling_values.xlsx              giá trị điền cho từng đơn vị (dùng chung mọi ngày; sửa trực tiếp)
#
#  2-script/  MÃ NGUỒN - file này
#
#  3-output/  ĐẦU RA - script chỉ GHI vào đây
#      actual_duty.xlsx                     thực tế trực cào từ web, gom mọi ngày vào 1 file (cột date)
#
#  Desktop/Báo cáo ngày dd.mm.yyyy/   NGOÀI dự án, không phải output chính
#      Báo ngắn gọn (.docx) + Báo cáo ngày (.xlsx)
# ════════════════════════════════════════════════════════════════════
BASE_DIR = Path(__file__).resolve().parent.parent   # tính theo vị trí file, không phụ thuộc thư mục chạy
INPUT_DIR = BASE_DIR / "1-input"
OUTPUT_DIR = BASE_DIR / "3-output"

# --- ĐẦU VÀO (chỉ đọc) ---
ACCOUNT_FILE_PATH = str(INPUT_DIR / "account.txt")
DATA_FILE_DIR = str(INPUT_DIR)
DATA_FILE_PATTERN = re.compile(r"^weekly_schedule_(\d{4}\.\d{2}\.\d{2})\.xlsx$")
WEEK_LENGTH_DAYS = 7   # tuần bắt đầu từ ngày trong tên file và kéo dài 7 ngày (vd 11 -> 17)

# --- DỮ LIỆU ĐÃ XỬ LÝ (1-input/processed_data) ---
PROCESSED_DIR = INPUT_DIR / "processed_data"
ENTRY_DATA_XLSX_PATH = str(PROCESSED_DIR / "daily_entry_data.xlsx")   # tab: people, phone_numbers
ENTRY_PEOPLE_SHEET = "people"
ENTRY_PHONE_SHEET = "phone_numbers"
FILLING_VALUES_XLSX_PATH = str(PROCESSED_DIR / "filling_values.xlsx")

# --- ĐẦU RA (ghi vào 3-output) ---
# Các file cũ (chỉ để nhập lịch sử 1 lần nếu còn tồn tại, script KHÔNG còn cần chúng):
OLD_SCHEDULE_XLSX_PATH = str(OUTPUT_DIR / "schedule.xlsx")
OLD_PHONE_XLSX_PATH = str(OUTPUT_DIR / "phone_numbers.xlsx")
OLD_FILLING_VALUES_XLSX_PATH = str(OUTPUT_DIR / "filling_values.xlsx")
LEGACY_XLSX_PATH = str(OUTPUT_DIR / "weekly_schedule.xlsx")   # file gộp 3 sheet đời đầu
ACTUAL_DUTY_XLSX_PATH = str(OUTPUT_DIR / "actual_duty.xlsx")   # thực tế trực: gom mọi ngày vào 1 file (cột date)
ACTUAL_DUTY_NAME = "actual_duty.xlsx"
OLD_SCHEDULE_DIR = str(OUTPUT_DIR / "schedule")   # thư mục cũ schedule_YYYYMMDD.xlsx (chỉ để nhập lịch sử 1 lần)
SCHEDULE_114_PATH = str(OUTPUT_DIR / "schedule_114.xlsx")   # khai báo sẵn nhưng script hiện không dùng

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(PROCESSED_DIR, exist_ok=True)
driver = None


def find_data_file_for_date(target_date=None, data_dir=DATA_FILE_DIR):
    """
    Look for a file named weekly_schedule_{YYYY.MM.DD}.xlsx in data_dir, where the
    date in the name is the FIRST day of the week. The week covers WEEK_LENGTH_DAYS
    days from that date (e.g. 2026.12.11 -> 2026.12.17). Returns the file whose week
    contains target_date (defaults to today).
    Raises FileNotFoundError if no matching file exists.
    """
    if target_date is None:
        target_date = datetime.date.today()
    elif isinstance(target_date, datetime.datetime):
        target_date = target_date.date()

    if not os.path.isdir(data_dir):
        raise FileNotFoundError(f"Data directory not found: {data_dir}")

    best = None  # (start_date, fname) - latest start that still covers target_date
    for fname in sorted(os.listdir(data_dir)):
        m = DATA_FILE_PATTERN.match(fname)
        if not m:
            continue
        try:
            start_date = datetime.datetime.strptime(m.group(1), "%Y.%m.%d").date()
        except ValueError:
            continue
        end_date = start_date + datetime.timedelta(days=WEEK_LENGTH_DAYS - 1)
        if start_date <= target_date <= end_date and (best is None or start_date > best[0]):
            best = (start_date, fname)

    if best:
        return os.path.join(data_dir, best[1])

    raise FileNotFoundError(
        f"No weekly_schedule_{{start}}.xlsx file in '{data_dir}' covers "
        f"{target_date.strftime('%Y.%m.%d')}. Expected a file like "
        f"'weekly_schedule_YYYY.MM.DD.xlsx' whose start date is within the last "
        f"{WEEK_LENGTH_DAYS - 1} days."
    )

# test_mode = 1
test_mode = 0
schedule_df = None
phone_df = None
filling_values_df = None
emergency_mode = False  # set at startup via ask_emergency_mode()
hide_browser = 1
# hide_browser = 0

def normalize_date(date_str):
    date_str = str(date_str).strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            dt = datetime.datetime.strptime(date_str, fmt)
            return dt.strftime("%d/%m/%Y")
        except ValueError:
            continue
    return date_str

def open_browser(debug_comment):
    if debug_comment == 1:
        print("[~] Launching browser...", end="", flush=True)

    global driver
    chrome_options = Options()
    chrome_options.add_argument("--disable-extensions")
    chrome_options.add_argument("--remote-allow-origins=*")
    chrome_options.add_experimental_option("detach", True)

    if hide_browser == 1:
        chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--window-size=1920,1080")

    driver = webdriver.Chrome(options=chrome_options)
    driver.maximize_window()

    if debug_comment == 1:
        print("\r[✓] Launching browser...    ", flush=True)

    return driver

def load_accounts(file_path=ACCOUNT_FILE_PATH):
    accounts = {}
    current_name = None
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.endswith("{"):
                current_name = line[:-1].strip()
                accounts[current_name] = {}
            elif ":" in line:
                key, value = line.split(":", 1)
                accounts[current_name][key.strip()] = value.strip()
    return accounts


def log_in(account_name, debug_comment):
    if debug_comment == 1:
        print(f"[~] Logging in as [{account_name}]...", end="", flush=True)

    account = load_accounts()[account_name]
    username = account["account"]
    password = account["password"]

    # Increased timeout to 15 seconds to account for network/system lag
    wait = WebDriverWait(driver, 15)

    for attempt in range(3):
        try:
            # Force the browser to go to the login URL
            driver.get("https://qtud.csdlcbcs.vn/auth/login")
            
            # Wait for the username field to be present
            username_field = wait.until(EC.presence_of_element_located((By.ID, "login-form_userName")))
            password_field = driver.find_element(By.ID, "login-form_password")
            login_button = driver.find_element(By.XPATH, "//button[@type='submit']")

            # Clear fields before sending keys (prevents typing over existing text)
            username_field.send_keys(Keys.CONTROL + "a")
            username_field.send_keys(Keys.BACKSPACE)
            username_field.send_keys(username)
            
            password_field.send_keys(Keys.CONTROL + "a")
            password_field.send_keys(Keys.BACKSPACE)
            password_field.send_keys(password)
            
            try:
                login_button.click()
            except Exception:
                driver.execute_script("arguments[0].click();", login_button)

            # Wait until the login button goes stale (meaning the page has navigated away)
            wait.until(EC.staleness_of(login_button))
            
            # Break the loop if successful
            break
            
        except Exception as e:
            if attempt < 2:
                if debug_comment == 1:
                    print(f"\n[!] Timeout waiting for login page. Retrying ({attempt + 1}/3)...", flush=True)
                time.sleep(2)  # Wait 2 seconds before trying again
            else:
                if debug_comment == 1:
                    print(f"\n[!] Failed to log in after 3 attempts.", flush=True)
                raise e

    if debug_comment == 1:
        print("\r[✓] Logging in ...", flush=True)
    return wait


def open_management_tab(debug_comment):
    if debug_comment == 1:
        print("[~] Opening management tab...", end="", flush=True)

    wait = WebDriverWait(driver, 10)

    ttch_button = wait.until(
        EC.element_to_be_clickable((By.XPATH, "//p[text()='TTCH']/ancestor::div[contains(@class, 'max-w-40')]"))
    )

    try:
        ttch_button.click()
    except Exception as e:
        if debug_comment == 1:
            print(f"\n[!] Standard click failed ({e}), trying JS click...", flush=True)
        driver.execute_script("arguments[0].click();", ttch_button)

    # --- RETRY LOGIC FOR 'QUẢN TRỊ' ---
    for attempt in range(3):
        try:
            quan_tri_menu = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//span[@class='ant-menu-title-content' and text()='Quản trị']"))
            )
            try:
                quan_tri_menu.click()
            except Exception:
                driver.execute_script("arguments[0].click();", quan_tri_menu)
            
            # If we successfully clicked, break out of the retry loop
            break
        except Exception as e:
            if attempt < 2:
                time.sleep(1)  # Brief pause to let the DOM settle before retrying
            else:
                if debug_comment == 1:
                    print(f"\n[!] Failed to click 'Quản trị' after 3 attempts.", flush=True)
                raise e

    lich_truc_text = "Lịch trực sẵn sàng chữa cháy, cứu nạn, cứu hộ"
    lich_truc_menu = wait.until(
        EC.element_to_be_clickable((By.XPATH, f"//span[@class='ant-menu-title-content' and text()='{lich_truc_text}']"))
    )
    
    try:
        lich_truc_menu.click()
    except Exception:
        driver.execute_script("arguments[0].click();", lich_truc_menu)

    if debug_comment == 1:
        print("\r[✓] Opening management tab...    ", flush=True)


def click_add_new_button(debug_comment):
    if debug_comment == 1:
        print("[~] Clicking 'Thêm mới' button...", end="", flush=True)

    wait = WebDriverWait(driver, 10)
    them_moi_button = wait.until(
        EC.element_to_be_clickable((By.ID, "battleCalendar_button_create"))
    )

    try:
        them_moi_button.click()
    except Exception:
        driver.execute_script("arguments[0].click();", them_moi_button)

    if debug_comment == 1:
        print("\r[✓] Clicking 'Thêm mới' button...   ", flush=True)


def complete_action(debug_comment):
    if debug_comment == 1:
        print("[~] Completing action...", end="", flush=True)

    wait = WebDriverWait(driver, 10)

    if test_mode == 1:
        button = wait.until(
            EC.element_to_be_clickable((By.ID, "online-calendar-button_cancel"))
        )
    else:
        button = wait.until(
            EC.element_to_be_clickable((By.ID, "online-calendar-create_button"))
        )

    try:
        button.click()
    except Exception:
        driver.execute_script("arguments[0].click();", button)

    try:
        confirm_btn = wait.until(
            EC.element_to_be_clickable((By.XPATH, "//span[text()='Đồng ý'] | //button[span[text()='Đồng ý']]"))
        )
        confirm_btn.click()
    except Exception:
        pass

    if debug_comment == 1:
        print("\r[✓] Completing action...   ", flush=True)


COLUMN_RENAME_MAP = {
    "Đơn vị": "unit",
    "Lãnh đạo Phòng": "department_leader",
    "Trực chỉ huy cấp Đội (Đội CTCC &CNCH)": "team_commander_duty",
    "Trực ban": "duty_officer",
    "Đội Tham mưu": "staff_team",
    "Đội Công tác phòng cháy": "fire_prevention_team",
    "Đội Hậu cần QLPTPCCC và CNCH": "logistics_team",
    "TRUNG TÂM THÔNG TIN CHỈ HUY 114": "command_center_114",
    "Đội Cảnh sát PCCC và CNCH trên sông": "river_police_team",
    "Đội Trên sông KV Sóc Trăng": "river_soc_trang_team",
    "Đội chữa cháy và CNCH KV số 1": "fire_rescue_zone_1",
    "Đội chữa cháy và CNCH KV số 3": "fire_rescue_zone_3",
    "Đội chữa cháy và CNCH KV số 4": "fire_rescue_zone_4",
    "Đội chữa cháy và CNCH KV số 5": "fire_rescue_zone_5",
    "Đội chữa cháy và CNCH KV số 6": "fire_rescue_zone_6",
    "Đội chữa cháy và CNCH KV số 7": "fire_rescue_zone_7",
    "Đội chữa cháy và CNCH KV số 8": "fire_rescue_zone_8",
    "Đội chữa cháy và CNCH KV số 9": "fire_rescue_zone_9",
    "Đội chữa cháy và CNCH KV số 10": "fire_rescue_zone_10",
    "Đội chữa cháy và CNCH KV số 11": "fire_rescue_zone_11",
    "Đội chữa cháy và CNCH KV số 12": "fire_rescue_zone_12",
    "Đội chữa cháy và CNCH khu vực Cái Tắc": "fire_rescue_cai_tac",
    "Đội chữa cháy và CNCH KV Cây Dương": "fire_rescue_cay_duong",
    "Đội chữa cháy và CNCH KV Vị Thanh": "fire_rescue_vi_thanh",
    "Đội chữa cháy và CNCH KV Sóc Trăng": "fire_rescue_soc_trang",
    "Đội chữa cháy và CNCH KV Vĩnh Châu": "fire_rescue_vinh_chau",
    "Đội chữa cháy và CNCH KV Trần Đề": "fire_rescue_tran_de",
    "Đội chữa cháy và CNCH KV Ngã Năm": "fire_rescue_nga_nam",
    "Đội chữa cháy và CNCH KV Phú Tâm": "fire_rescue_phu_tam",
}

PHONE_NUMBER_XLSX_PATH = "phone_number_person_data.xlsx"
PHONE_PATTERN = re.compile(r"(0\d(?:[.\s]?\d){8,9})")

def format_time_range(text):
    if not text:
        return text
    
    # 1. Convert "(Từ 07h đến 17h)" or "(từ 07h00 đến 17h00)" -> "(07h-17h)"
    text = re.sub(r'(?i)\(\s*từ\s+([\w]+)\s+đến\s+([\w]+)\s*\)', r'(\1-\2)', text)
    
    # 2. Remove extra spaces around hyphens: "(07h00 - 14h00)" -> "(07h00-14h00)"
    text = re.sub(r'\(\s*([\w]+)\s*-\s*([\w]+)\s*\)', r'(\1-\2)', text)
    
    # 3. Add '00' to times that just end in 'h' (e.g., 07h -> 07h00)
    def fix_h_format(match):
        t1, t2 = match.groups()
        if t1.endswith('h'): t1 += '00'
        if t2.endswith('h'): t2 += '00'
        return f"({t1}-{t2})"
        
    text = re.sub(r'\(([\d]+h[\d]*)-([\d]+h[\d]*)\)', fix_h_format, text)
    
    return text

def split_name_phone(cell):
    if pd.isna(cell):
        return None, None

    text = str(cell).strip()
    if not text:
        return None, None

    # Search for the phone number anywhere in the cell
    match = PHONE_PATTERN.search(text)
    if not match:
        # If no phone number is found, collapse newlines and format time range
        name = re.sub(r'\s+', ' ', text).strip()
        name = format_time_range(name)
        return name if name else None, None

    # Extract the exact string that matched the phone number
    phone_raw = match.group(1)
    
    # Remove dots and spaces to get a clean digits-only number
    phone = re.sub(r"[.\s]", "", phone_raw)

    # Remove the phone number string from the original text
    name_part = text.replace(phone_raw, "")
    
    # Clean up the remaining text (Name + Time) by squashing newlines/spaces
    name = re.sub(r'\s+', ' ', name_part).strip(" -")
    
    # Apply standard formatting to the time range
    name = format_time_range(name)

    return (name if name else None), phone


UNIT_CODE_LABELS = {
    "department_leader": "Lãnh đạo Phòng",
    "team_commander_duty": "Trực chỉ huy cấp Đội (Đội CTCC &CNCH)",
    "duty_officer": "Trực ban",
    "staff_team": "Đội Tham mưu",
    "logistics_team": "Đội Hậu cần QLPTPCCC và CNCH",
}

FILLING_VALUES_COLUMNS = [
    "Tổng số CBCS", "Số CBCS trực", "Tổng số phương tiện", "Số phương tiện hoạt động",
    "Số phương tiện trực", "Xe chữa cháy", "Xe thang", "Xe cứu nạn, cứu hộ",
    "Xe trạm bơm", "Xe chở nước", "Xe chỉ huy chữa cháy, cứu nạn, cứu hộ",
    "Xe chở phương tiện", "Xe chở quân", "Xe hút khói", "Xe cứu thương",
    "Xe trung tâm thông tin chỉ huy", "Mô tô chữa cháy, cứu hộ, cứu thương",
    "Tàu chữa cháy", "Canô chữa cháy, cứu nạn, cứu hộ",
    "Xuồng cứu nạn, cứu hộ (có động cơ)", "Mô tô nước",
    "Máy bơm chữa cháy (khiêng tay)", "Máy bơm nổi chữa cháy",
    "Robot chữa cháy, cứu nạn, cứu hộ",
    "Phương tiện bay không người lái CC, CNCH", "Máy nạp khí sạch",
    "Chất tạo bọt chữa cháy thông thường", "Chất tạo bọt chữa cháy công nghệ CAFS",
    "Chất tạo bọt chữa cháy công nghệ 1-7", "Mặt nạ phòng độc cách ly",
    "Bộ đàm cầm tay VHF/UHF", "Ghi chú",
]

DEFAULT_VALUES_BY_UNIT = {
    "department_leader": {
        "Tổng số CBCS": "9", "Số CBCS trực": "1", "Tổng số phương tiện": "0",
        "Số phương tiện hoạt động": "0", "Số phương tiện trực": "0", "Xe chữa cháy": "0",
        "Xe thang": "0", "Xe cứu nạn, cứu hộ": "0", "Xe trạm bơm": "0", "Xe chở nước": "0",
        "Xe chỉ huy chữa cháy, cứu nạn, cứu hộ": "0", "Xe chở phương tiện": "0",
        "Xe chở quân": "0", "Xe hút khói": "0", "Xe cứu thương": "0",
        "Xe trung tâm thông tin chỉ huy": "0", "Mô tô chữa cháy, cứu hộ, cứu thương": "0",
        "Tàu chữa cháy": "0", "Canô chữa cháy, cứu nạn, cứu hộ": "0",
        "Xuồng cứu nạn, cứu hộ (có động cơ)": "0", "Mô tô nước": "0",
        "Máy bơm chữa cháy (khiêng tay)": "0", "Máy bơm nổi chữa cháy": "0",
        "Robot chữa cháy, cứu nạn, cứu hộ": "0", "Phương tiện bay không người lái CC, CNCH": "0",
        "Máy nạp khí sạch": "0", "Chất tạo bọt chữa cháy thông thường": "0",
        "Chất tạo bọt chữa cháy công nghệ CAFS": "0", "Chất tạo bọt chữa cháy công nghệ 1-7": "0",
        "Mặt nạ phòng độc cách ly": "0", "Bộ đàm cầm tay VHF/UHF": "0", "Ghi chú": "-",
    },
    "team_commander_duty": {
        "Tổng số CBCS": "19", "Số CBCS trực": "8", "Tổng số phương tiện": "4",
        "Số phương tiện hoạt động": "4", "Số phương tiện trực": "4", "Xe chữa cháy": "1",
        "Xe thang": "1", "Xe cứu nạn, cứu hộ": "0", "Xe trạm bơm": "0", "Xe chở nước": "0",
        "Xe chỉ huy chữa cháy, cứu nạn, cứu hộ": "1", "Xe chở phương tiện": "0",
        "Xe chở quân": "0", "Xe hút khói": "0", "Xe cứu thương": "0",
        "Xe trung tâm thông tin chỉ huy": "0", "Mô tô chữa cháy, cứu hộ, cứu thương": "0",
        "Tàu chữa cháy": "0", "Canô chữa cháy, cứu nạn, cứu hộ": "0",
        "Xuồng cứu nạn, cứu hộ (có động cơ)": "0", "Mô tô nước": "0",
        "Máy bơm chữa cháy (khiêng tay)": "1", "Máy bơm nổi chữa cháy": "0",
        "Robot chữa cháy, cứu nạn, cứu hộ": "0", "Phương tiện bay không người lái CC, CNCH": "0",
        "Máy nạp khí sạch": "0", "Chất tạo bọt chữa cháy thông thường": "600",
        "Chất tạo bọt chữa cháy công nghệ CAFS": "0", "Chất tạo bọt chữa cháy công nghệ 1-7": "0",
        "Mặt nạ phòng độc cách ly": "6", "Bộ đàm cầm tay VHF/UHF": "2", "Ghi chú": "-",
    },
    "staff_team": {
        "Tổng số CBCS": "16", "Số CBCS trực": "2", "Tổng số phương tiện": "0",
        "Số phương tiện hoạt động": "0", "Số phương tiện trực": "0", "Xe chữa cháy": "0",
        "Xe thang": "0", "Xe cứu nạn, cứu hộ": "0", "Xe trạm bơm": "0", "Xe chở nước": "0",
        "Xe chỉ huy chữa cháy, cứu nạn, cứu hộ": "0", "Xe chở phương tiện": "0",
        "Xe chở quân": "0", "Xe hút khói": "0", "Xe cứu thương": "0",
        "Xe trung tâm thông tin chỉ huy": "0", "Mô tô chữa cháy, cứu hộ, cứu thương": "0",
        "Tàu chữa cháy": "0", "Canô chữa cháy, cứu nạn, cứu hộ": "0",
        "Xuồng cứu nạn, cứu hộ (có động cơ)": "0", "Mô tô nước": "0",
        "Máy bơm chữa cháy (khiêng tay)": "0", "Máy bơm nổi chữa cháy": "0",
        "Robot chữa cháy, cứu nạn, cứu hộ": "0", "Phương tiện bay không người lái CC, CNCH": "0",
        "Máy nạp khí sạch": "0", "Chất tạo bọt chữa cháy thông thường": "0",
        "Chất tạo bọt chữa cháy công nghệ CAFS": "0", "Chất tạo bọt chữa cháy công nghệ 1-7": "0",
        "Mặt nạ phòng độc cách ly": "0", "Bộ đàm cầm tay VHF/UHF": "0", "Ghi chú": "-",
    },
    "duty_officer": {
        "Tổng số CBCS": "5", "Số CBCS trực": "1", "Tổng số phương tiện": "0",
        "Số phương tiện hoạt động": "0", "Số phương tiện trực": "0", "Xe chữa cháy": "0",
        "Xe thang": "0", "Xe cứu nạn, cứu hộ": "0", "Xe trạm bơm": "0", "Xe chở nước": "0",
        "Xe chỉ huy chữa cháy, cứu nạn, cứu hộ": "0", "Xe chở phương tiện": "0",
        "Xe chở quân": "0", "Xe hút khói": "0", "Xe cứu thương": "0",
        "Xe trung tâm thông tin chỉ huy": "0", "Mô tô chữa cháy, cứu hộ, cứu thương": "0",
        "Tàu chữa cháy": "0", "Canô chữa cháy, cứu nạn, cứu hộ": "0",
        "Xuồng cứu nạn, cứu hộ (có động cơ)": "0", "Mô tô nước": "0",
        "Máy bơm chữa cháy (khiêng tay)": "0", "Máy bơm nổi chữa cháy": "0",
        "Robot chữa cháy, cứu nạn, cứu hộ": "0", "Phương tiện bay không người lái CC, CNCH": "0",
        "Máy nạp khí sạch": "0", "Chất tạo bọt chữa cháy thông thường": "0",
        "Chất tạo bọt chữa cháy công nghệ CAFS": "0", "Chất tạo bọt chữa cháy công nghệ 1-7": "0",
        "Mặt nạ phòng độc cách ly": "0", "Bộ đàm cầm tay VHF/UHF": "0", "Ghi chú": "-",
    },
    "logistics_team": {
        "Tổng số CBCS": "10", "Số CBCS trực": "1", "Tổng số phương tiện": "3",
        "Số phương tiện hoạt động": "3", "Số phương tiện trực": "0", "Xe chữa cháy": "0",
        "Xe thang": "0", "Xe cứu nạn, cứu hộ": "0", "Xe trạm bơm": "0", "Xe chở nước": "0",
        "Xe chỉ huy chữa cháy, cứu nạn, cứu hộ": "0", "Xe chở phương tiện": "0",
        "Xe chở quân": "0", "Xe hút khói": "0", "Xe cứu thương": "0",
        "Xe trung tâm thông tin chỉ huy": "0", "Mô tô chữa cháy, cứu hộ, cứu thương": "0",
        "Tàu chữa cháy": "0", "Canô chữa cháy, cứu nạn, cứu hộ": "0",
        "Xuồng cứu nạn, cứu hộ (có động cơ)": "0", "Mô tô nước": "0",
        "Máy bơm chữa cháy (khiêng tay)": "0", "Máy bơm nổi chữa cháy": "0",
        "Robot chữa cháy, cứu nạn, cứu hộ": "0", "Phương tiện bay không người lái CC, CNCH": "0",
        "Máy nạp khí sạch": "0", "Chất tạo bọt chữa cháy thông thường": "0",
        "Chất tạo bọt chữa cháy công nghệ CAFS": "0", "Chất tạo bọt chữa cháy công nghệ 1-7": "0",
        "Mặt nạ phòng độc cách ly": "0", "Bộ đàm cầm tay VHF/UHF": "0",
        "Ghi chú": "03 xe ô tô công vụ",
    },
}

def build_filling_values_sheet():
    """First-run only: one row per unit with the default values (same every day)."""
    rows = []
    for unit_code, unit_label in UNIT_CODE_LABELS.items():
        row = {"unit_code": unit_code, "unit": unit_label}
        row.update(DEFAULT_VALUES_BY_UNIT.get(unit_code, {}))
        rows.append(row)
    return pd.DataFrame(rows)


def get_filling_values_sheet():
    """
    Load filling_values.xlsx: ONE row per unit_code, used for every day (no date column).
    - File missing/empty -> build from defaults and save.
    - Old format (has a 'date' column) -> keep the most recent row of each unit, drop 'date', save.
    - Unit codes missing from the file are appended with their defaults.
    The file is only rewritten when something above changed, so edits made in Excel are kept.
    """
    df = _read_table(FILLING_VALUES_XLSX_PATH)
    changed = False

    if df is None or df.empty or "unit_code" not in df.columns:
        df = build_filling_values_sheet()
        changed = True
    else:
        df["unit_code"] = df["unit_code"].astype(str).str.strip()
        if "date" in df.columns:
            dates = pd.to_datetime(df["date"].apply(normalize_date), format="%d/%m/%Y", errors="coerce")
            df = (df.assign(_d=dates).sort_values("_d", kind="stable")
                    .drop_duplicates(subset="unit_code", keep="last")
                    .drop(columns=["date", "_d"]))
            changed = True
        if df["unit_code"].duplicated().any():
            df = df.drop_duplicates(subset="unit_code", keep="first")
            changed = True

        missing = [c for c in UNIT_CODE_LABELS if c not in set(df["unit_code"])]
        if missing:
            new_rows = []
            for unit_code in missing:
                row = {"unit_code": unit_code, "unit": UNIT_CODE_LABELS[unit_code]}
                row.update(DEFAULT_VALUES_BY_UNIT.get(unit_code, {}))
                new_rows.append(row)
            df = pd.concat([df, pd.DataFrame(new_rows)], ignore_index=True)
            changed = True

    unit_order = {code: i for i, code in enumerate(UNIT_CODE_LABELS.keys())}
    df = (df.assign(_o=df["unit_code"].map(unit_order).fillna(999))
            .sort_values("_o", kind="stable").drop(columns="_o").reset_index(drop=True))

    if changed:
        df.to_excel(FILLING_VALUES_XLSX_PATH, sheet_name="filling_values", index=False)
    return df


# Chỉ giữ các cột thực sự dùng: những giá trị điền lên hệ thống (theo running_accounts
# trong import_schedule) + người trực 114. Mọi cột khác của file đầu vào bị bỏ.
SCHEDULE_KEEP_COLUMNS = [
    "date",
    "department_leader",
    "team_commander_duty",
    "staff_team", "staff_team_1",
    "duty_officer",
    "logistics_team",
    "command_center_114", "command_center_114_1",
]


def _first_existing_table(*candidates):
    """candidates: (path, sheet_name_or_0). Return the first one that reads OK, else None."""
    for path, sheet in candidates:
        if os.path.exists(path):
            try:
                return pd.read_excel(path, sheet_name=sheet, dtype=str)
            except Exception:
                continue
    return None


def _duty_date_label(date_str):
    """'YYYYMMDD' -> 'dd/mm/YYYY' (nhãn ngày lưu trong cột date của actual_duty.xlsx)."""
    return datetime.datetime.strptime(date_str, "%Y%m%d").strftime("%d/%m/%Y")


def load_actual_duty(date_str):
    """
    Trả về bảng thực tế trực của một ngày (date_str = 'YYYYMMDD', bỏ cột date),
    hoặc None nếu chưa có file / chưa có dữ liệu ngày đó.
    """
    if not os.path.exists(ACTUAL_DUTY_XLSX_PATH):
        return None
    try:
        df = pd.read_excel(ACTUAL_DUTY_XLSX_PATH, dtype=str)
    except Exception as e:
        print(f"[!] Error reading {ACTUAL_DUTY_NAME}: {e}", flush=True)
        return None
    if "date" not in df.columns:
        return None
    day = df[df["date"].apply(normalize_date) == _duty_date_label(date_str)]
    if day.empty:
        return None
    return day.drop(columns="date").reset_index(drop=True)


def save_actual_duty(df, date_str):
    """Ghi thực tế trực của một ngày vào actual_duty.xlsx; chạy lại trong ngày thì thay dòng của ngày đó."""
    label = _duty_date_label(date_str)
    new_day = df.copy()
    new_day.insert(0, "date", label)
    new_day = new_day.astype(str).replace({"nan": "", "None": "", "<NA>": ""})
    frames = []
    if os.path.exists(ACTUAL_DUTY_XLSX_PATH):
        try:
            old = pd.read_excel(ACTUAL_DUTY_XLSX_PATH, dtype=str).fillna("")
            old = old[old["date"].apply(normalize_date) != label]
            frames.append(old)
        except Exception as e:
            print(f"[!] Could not read existing {ACTUAL_DUTY_NAME} (will not overwrite): {e}", flush=True)
            raise
    frames.append(new_day)
    combined = pd.concat(frames, ignore_index=True)
    combined.to_excel(ACTUAL_DUTY_XLSX_PATH, sheet_name="actual_duty", index=False)


def migrate_legacy_workbook():
    """
    Một lần duy nhất, để không mất lịch sử khi chuyển sang processed_data/:
    - 1-input/processed_data/daily_entry_data.xlsx chưa có -> dựng từ 3-output/schedule.xlsx + phone_numbers.xlsx
      (hoặc từ 2 sheet của weekly_schedule.xlsx đời đầu).
    - actual_duty.xlsx chưa có -> gom các file 3-output/schedule/schedule_YYYYMMDD.xlsx cũ.
    - filling_values.xlsx chưa có -> lấy từ 3-output/filling_values.xlsx (hoặc sheet của file đời đầu).
    Không còn file cũ thì bỏ qua. File cũ được giữ nguyên, bạn có thể xoá sau.
    """
    if not os.path.exists(ENTRY_DATA_XLSX_PATH):
        people = _first_existing_table((OLD_SCHEDULE_XLSX_PATH, 0), (LEGACY_XLSX_PATH, "schedule"))
        phones = _first_existing_table((OLD_PHONE_XLSX_PATH, 0), (LEGACY_XLSX_PATH, "phone_numbers"))
        if people is not None:
            with pd.ExcelWriter(ENTRY_DATA_XLSX_PATH, engine="openpyxl") as writer:
                people.to_excel(writer, sheet_name=ENTRY_PEOPLE_SHEET, index=False)
                (phones if phones is not None else pd.DataFrame(columns=["name", "number"])).to_excel(
                    writer, sheet_name=ENTRY_PHONE_SHEET, index=False)

    if not os.path.exists(ACTUAL_DUTY_XLSX_PATH) and os.path.isdir(OLD_SCHEDULE_DIR):
        frames = []
        for fname in sorted(os.listdir(OLD_SCHEDULE_DIR)):
            m = re.match(r"^schedule_(\d{8})\.xlsx$", fname)
            if not m:
                continue
            try:
                day = pd.read_excel(os.path.join(OLD_SCHEDULE_DIR, fname), dtype=str).fillna("")
                day.insert(0, "date", _duty_date_label(m.group(1)))
                frames.append(day)
            except Exception:
                continue
        if frames:
            pd.concat(frames, ignore_index=True).to_excel(
                ACTUAL_DUTY_XLSX_PATH, sheet_name="actual_duty", index=False)

    if not os.path.exists(FILLING_VALUES_XLSX_PATH):
        fv = _first_existing_table((OLD_FILLING_VALUES_XLSX_PATH, 0), (LEGACY_XLSX_PATH, "filling_values"))
        if fv is not None:
            fv.to_excel(FILLING_VALUES_XLSX_PATH, sheet_name="filling_values", index=False)


def _read_table(path, date_col=False, sheet_name=0):
    """Read one sheet of a processed_data file (all str). Returns None if missing/unreadable."""
    if not os.path.exists(path):
        return None
    try:
        df = pd.read_excel(path, sheet_name=sheet_name, dtype=str)
        if date_col:
            df["date"] = df["date"].apply(normalize_date)
        return df
    except Exception:
        return None


def get_weekly_schedule():
    print("[~] Reading weekly schedule...", end="", flush=True)
    migrate_legacy_workbook()

    global schedule_df, phone_df

    data_file_path = find_data_file_for_date()
    print(f"\n[i] Using data file: {data_file_path}", flush=True)

    df = pd.read_excel(data_file_path)
    # ... rest of the function unchanged (COLUMN_RENAME_MAP logic, etc.)
    
    # --- NEW DYNAMIC RENAMING LOGIC ---
    new_columns = {}
    for col in df.columns:
        col_str = str(col).strip()
        
        # 1. If the exact column name is already in the map, use it
        if col_str in COLUMN_RENAME_MAP:
            new_columns[col] = COLUMN_RENAME_MAP[col_str]
        else:
            # 2. Check for dynamic patterns like "Base Name (1)", "Base Name (2)"
            match = re.search(r"^(.*?)\s*\((\d+)\)$", col_str)
            if match:
                base_name = match.group(1).strip()  # e.g., "Đội chữa cháy và CNCH KV số 1"
                num_suffix = match.group(2)         # e.g., "1" or "2"
                
                # If the base name exists in our map, append the _number
                if base_name in COLUMN_RENAME_MAP:
                    base_eng = COLUMN_RENAME_MAP[base_name]
                    new_columns[col] = f"{base_eng}_{num_suffix}"
                else:
                    new_columns[col] = col_str # Base name not found, keep original
            else:
                new_columns[col] = col_str # No number suffix found, keep original
                
    # Apply the newly generated dynamic column names
    df = df.rename(columns=new_columns)
    # ----------------------------------

    unit_split = df["unit"].astype(str).str.split("\n", n=1, expand=True)
    df.insert(0, "day_of_week", unit_split[0].str.strip())
    df.insert(0, "date", unit_split[1].str.strip().apply(normalize_date))
    df = df.drop(columns=["unit"])

    # Bỏ mọi cột không cần (kể cả day_of_week); chỉ giữ SCHEDULE_KEEP_COLUMNS
    missing_cols = [c for c in SCHEDULE_KEEP_COLUMNS if c not in df.columns and c != "command_center_114_1"
                    and c != "staff_team_1"]
    if missing_cols:
        print(f"\n[!] Columns missing in data file: {missing_cols}", flush=True)
    df = df[[c for c in SCHEDULE_KEEP_COLUMNS if c in df.columns]]

    name_phone_records = []
    data_columns = [col for col in df.columns if col != "date"]

    for col in data_columns:
        names = []
        for cell in df[col]:
            name, phone = split_name_phone(cell)
            names.append(name)
            if name and phone:
                # Keep only the part of the name before the "(" character
                core_name = name.split('(')[0].strip() 
                name_phone_records.append({"name": core_name, "number": phone})
                
        df[col] = names

    new_phone_df = pd.DataFrame(name_phone_records, columns=["name", "number"])
    new_phone_df = new_phone_df.drop_duplicates()

    # --- Load whatever already exists so old weeks stay frozen instead of being wiped ---
    existing_schedule = _read_table(ENTRY_DATA_XLSX_PATH, date_col=True, sheet_name=ENTRY_PEOPLE_SHEET)
    existing_phone_df = _read_table(ENTRY_DATA_XLSX_PATH, sheet_name=ENTRY_PHONE_SHEET)

    # --- Merge schedule: dates already on file stay as-is unless the new read has
    #     that same date again (then the fresh version wins); dates not in the new
    #     read are left untouched (frozen); dates not seen before are appended. ---
    if existing_schedule is not None and not existing_schedule.empty:
        combined_schedule = pd.concat([existing_schedule, df], ignore_index=True)
        combined_schedule = combined_schedule.drop_duplicates(subset=["date"], keep="last")
    else:
        combined_schedule = df.copy()

    combined_schedule = combined_schedule.sort_values(
        by="date", key=lambda s: pd.to_datetime(s, format="%d/%m/%Y")
    ).reset_index(drop=True)
    # lịch sử cũ có thể còn cột thừa -> cắt cho gọn
    combined_schedule = combined_schedule[[c for c in SCHEDULE_KEEP_COLUMNS if c in combined_schedule.columns]]

    # --- Merge phone numbers: accumulate across weeks, just dedupe ---
    if existing_phone_df is not None and not existing_phone_df.empty:
        combined_phone_df = pd.concat([existing_phone_df, new_phone_df], ignore_index=True)
        combined_phone_df = combined_phone_df.drop_duplicates()
    else:
        combined_phone_df = new_phone_df

    with pd.ExcelWriter(ENTRY_DATA_XLSX_PATH, engine="openpyxl") as writer:
        combined_schedule.to_excel(writer, sheet_name=ENTRY_PEOPLE_SHEET, index=False)
        combined_phone_df.to_excel(writer, sheet_name=ENTRY_PHONE_SHEET, index=False)

    schedule_df = combined_schedule
    phone_df = combined_phone_df

    print("\r[✓] Reading weekly schedule...    ", flush=True)
    
def load_filling_values():
    global filling_values_df
    filling_values_df = get_filling_values_sheet()


ACCOUNT_TO_SCHEDULE_COLUMN = {
    "department_leader": "department_leader",
    "team_commander_duty": "team_commander_duty",
    "duty_officer": "duty_officer",
    "logistics_team": "logistics_team",
}

def filling_commander_data(unit_code, debug_comment):
    if debug_comment == 1:
        print("[~] Filling commanders data...", end="", flush=True)

    wait = WebDriverWait(driver, 10)

    commander_code_input = wait.until(EC.element_to_be_clickable((By.ID, "commanderCode")))
    commander_code_input.click()
    commander_code_input.send_keys("Khác")

    dropdown_option = wait.until(
        EC.element_to_be_clickable((
            By.XPATH,
            "//div[contains(@class, 'ant-select-item-option-content')]//div[text()='Khác'] | //div[contains(@class, 'ant-select-item-option-content') and text()='Khác']",
        ))
    )
    dropdown_option.click()

    today = datetime.datetime.now()
    today_str = today.strftime("%d/%m/%Y")

    row = schedule_df[schedule_df["date"] == today_str]
    if row.empty:
        if debug_comment == 1:
            print(f"\n[!] No schedule row found for date: {today_str}", flush=True)
        return

    if unit_code == "staff_team":
        if "staff_team" not in row.columns or "staff_team_1" not in row.columns:
            if debug_comment == 1:
                print("\n[!] Columns 'staff_team'/'staff_team_1' not found in schedule data.", flush=True)
            return

        name1 = str(row.iloc[0]["staff_team"])
        name2 = str(row.iloc[0]["staff_team_1"])
        commander_name = f"{name1} - {name2}"
        
        # Look up using only the first part of the name
        phone_lookup_name = name1.split('(')[0].strip()

    else:
        schedule_column = ACCOUNT_TO_SCHEDULE_COLUMN.get(unit_code, unit_code)
        if schedule_column not in row.columns:
            if debug_comment == 1:
                print(f"\n[!] Column '{schedule_column}' not found in schedule data.", flush=True)
            return

        commander_name = str(row.iloc[0][schedule_column])
        
        # Look up using only the first part of the name
        phone_lookup_name = commander_name.split('(')[0].strip()

    commander_name_input = wait.until(EC.element_to_be_clickable((By.ID, "commanderName")))
    commander_name_input.click()
    commander_name_input.send_keys(Keys.CONTROL + "a")
    commander_name_input.send_keys(Keys.BACKSPACE)
    commander_name_input.send_keys(commander_name)

    phone_row = phone_df[phone_df["name"] == phone_lookup_name]
    if phone_row.empty:
        if debug_comment == 1:
            print(f"\n[!] No phone number found for: {phone_lookup_name}", flush=True)
    else:
        commander_phone = phone_row.iloc[0]["number"]

        commander_phone_input = wait.until(EC.element_to_be_clickable((By.ID, "commanderPhoneNumber")))
        commander_phone_input.click()
        commander_phone_input.send_keys(Keys.CONTROL + "a")
        commander_phone_input.send_keys(Keys.BACKSPACE)
        commander_phone_input.send_keys(commander_phone)

    if debug_comment == 1:
        print("\r[✓] Filling form data...   ", flush=True)


FILL_OTHERS_FIELD_MAP = {
    "Tổng số CBCS": "totalNumberOfficers",
    "Số CBCS trực": "personnelOnDuty",
    "Tổng số phương tiện": "totalNumberVehicles",
    "Số phương tiện hoạt động": "vehiclesReady",
    "Xe chữa cháy": "fireTruck",
    "Xe thang": "aerialLadderTruck",
    "Xe cứu nạn, cứu hộ": "rescueTruck",
    "Xe trạm bơm": "firePumperTruck",
    "Xe chở nước": "waterTanker",
    "Xe chỉ huy chữa cháy, cứu nạn, cứu hộ": "commandVehicle",
    "Xe chở phương tiện": "equipmentTruck",
    "Xe chở quân": "armoredPersonnelCarrier",
    "Xe hút khói": "smokeExtractionVehicle",
    "Xe cứu thương": "ambulance",
    "Xe trung tâm thông tin chỉ huy": "fireCommandVehicle",
    "Mô tô chữa cháy, cứu hộ, cứu thương": "fireMotorcycle",
    "Tàu chữa cháy": "fireboat",
    "Canô chữa cháy, cứu nạn, cứu hộ": "fireRescueBoat",
    "Xuồng cứu nạn, cứu hộ (có động cơ)": "rescueBoat",
    "Mô tô nước": "rescueJetSki",
    "Máy bơm chữa cháy (khiêng tay)": "firePump",
    "Máy bơm nổi chữa cháy": "floatingFirePump",
    "Robot chữa cháy, cứu nạn, cứu hộ": "firefightingRobot",
    "Phương tiện bay không người lái CC, CNCH": "unmannedDrone",
    "Máy nạp khí sạch": "breathingAirCompressor",
    "Chất tạo bọt chữa cháy thông thường": "firefightingFoam",
    "Chất tạo bọt chữa cháy công nghệ CAFS": "cafsFoam",
    "Chất tạo bọt chữa cháy công nghệ 1-7": "penetratingFirefightingFoam",
    "Mặt nạ phòng độc cách ly": "selfContainedBreathingApparatus",
    "Bộ đàm cầm tay VHF/UHF": "vhfUhfPortableRadio",
    "Ghi chú": "note",
}


def fill_others_data(unit_code, debug_comment):
    if debug_comment == 1:
        print("[~] Filling other form data...", end="", flush=True)

    wait = WebDriverWait(driver, 10)

    row = filling_values_df[filling_values_df["unit_code"] == unit_code]

    if row.empty:
        if debug_comment == 1:
            print(f"\n[!] No filling_values row found for unit_code={unit_code}", flush=True)
        return

    row = row.iloc[0]

    for vn_column, element_id in FILL_OTHERS_FIELD_MAP.items():
        value = row.get(vn_column)
        if pd.isna(value) or str(value).strip() == "":
            continue

        val_str = str(value)
        if val_str.endswith(".0"):
            val_str = val_str[:-2]

        try:
            field = wait.until(EC.element_to_be_clickable((By.ID, element_id)))
            field.click()
            field.send_keys(Keys.CONTROL + "a")
            field.send_keys(Keys.BACKSPACE)
            field.send_keys(val_str)
        except Exception as e:
            if debug_comment == 1:
                print(f"\n[!] Could not fill '{element_id}': {e}", flush=True)

    if debug_comment == 1:
        print("\r[✓] Filling other form data...   ", flush=True)

def log_out(debug_comment):
    if debug_comment == 1:
        print("[~] Logging out...", end="", flush=True)

    wait = WebDriverWait(driver, 10)

    try:
        user_menu_xpath = "//button[@aria-label='Menu người dùng'] | //button[contains(@class, 'ant-dropdown-trigger')]"
        user_menu_btn = wait.until(EC.presence_of_element_located((By.XPATH, user_menu_xpath)))

        try:
            user_menu_btn.click()
        except Exception:
            driver.execute_script("arguments[0].click();", user_menu_btn)

        logout_xpath = "//span[contains(@class, 'ant-dropdown-menu-title-content') and text()='Đăng xuất']"
        logout_option = wait.until(EC.presence_of_element_located((By.XPATH, logout_xpath)))

        try:
            logout_option.click()
        except Exception:
            driver.execute_script("arguments[0].click();", logout_option)

        try:
            confirm_btn = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//span[text()='Đồng ý'] | //button[span[text()='Đồng ý']]"))
            )
            confirm_btn.click()
        except Exception:
            pass

        if debug_comment == 1:
            print("\r[✓] Logging out...   ", flush=True)

    except Exception as e:
        if debug_comment == 1:
            print(f"\n[!] Error during logout: {e}", flush=True)

def import_schedule():
    print("------------------------------------------------------------")
    print("IMPORT SCHEDULE")
    print("------------------------------------------------------------")

    get_weekly_schedule()
    load_filling_values()

    running_accounts = [
        "department_leader",
        "team_commander_duty",
        "staff_team",
        "duty_officer",
        "logistics_team",
    ]

    for running_account in running_accounts:
        print(f"[>] Processing account: [{running_account}]", flush=True)
        
        success = False
        for attempt in range(1, 4):  # Loop 3 times (1, 2, 3)
            try:
                # Open a fresh browser for the account
                open_browser(debug_comment=0)
                
                log_in(running_account, debug_comment=0)
                open_management_tab(debug_comment=0)
                click_add_new_button(debug_comment=0)
                filling_commander_data(running_account, debug_comment=0)
                fill_others_data(running_account, debug_comment=0)
                complete_action(debug_comment=0)
                log_out(debug_comment=0)
                
                # If everything succeeded, close browser and mark as success
                driver.quit()
                success = True
                break  # Exit the retry loop and move to the next account

            except Exception as e:
                print(f"\n[!] Error processing {running_account} (Attempt {attempt}/3). Retrying...", flush=True)
                
                # Force close the crashed/stuck browser before trying again
                try:
                    if driver:
                        driver.quit()
                except Exception:
                    pass
                
                time.sleep(3)  # Brief pause before restarting
        
        if not success:
            print(f"[!] Failed to process {running_account} after 3 attempts. Skipping to next account.", flush=True)

def build_headers(thead):
    """Flatten a multi-row (rowspan/colspan) <thead> into one header list."""
    rows = thead.find_all("tr")
    total_cols = sum(int(th.get("colspan", 1)) for th in rows[0].find_all(["th", "td"]))
    grid = [[""] * total_cols for _ in rows]
    occupied = {}
    for r, tr in enumerate(rows):
        c = 0
        for cell in tr.find_all(["th", "td"]):
            while occupied.get((r, c)):
                c += 1
            text = " ".join(cell.stripped_strings)
            rowspan = int(cell.get("rowspan", 1))
            colspan = int(cell.get("colspan", 1))
            for rr in range(r, r + rowspan):
                for cc in range(c, c + colspan):
                    grid[rr][cc] = text
                    occupied[(rr, cc)] = True
            c += colspan
    headers = []
    for col in range(total_cols):
        parts, prev = [], None
        for row in range(len(grid)):
            txt = grid[row][col].strip()
            if txt and txt != prev:
                parts.append(txt)
                prev = txt
        headers.append(" - ".join(parts))
    return headers


def parse_body(tbody):
    rows = []
    for tr in tbody.find_all("tr"):
        row = []
        for td in tr.find_all(["td", "th"]):
            text = " ".join(td.stripped_strings)
            colspan = int(td.get("colspan", 1))
            row.extend([text] * colspan)
        rows.append(row)
    return rows


def wait_for_admin_loading_spinner_gone(timeout=15):
    try:
        WebDriverWait(driver, timeout).until(
            EC.invisibility_of_element_located((By.CSS_SELECTOR, ".ant-spin-spinning"))
        )
    except Exception:
        pass


def wait_for_admin_table_rows(min_rows=1, timeout=15):
    def rows_present(d):
        try:
            tbody = d.find_element(By.CSS_SELECTOR, ".ant-table-body tbody")
            rows = tbody.find_elements(By.CSS_SELECTOR, "tr:not([aria-hidden='true'])")
            return len(rows) >= min_rows
        except Exception:
            return False
    WebDriverWait(driver, timeout).until(rows_present)


def wait_for_admin_table_stable(timeout=10, poll=0.5):
    deadline = time.time() + timeout
    prev_count = -1
    while time.time() < deadline:
        try:
            rows = driver.find_elements(By.CSS_SELECTOR, ".ant-table-body tbody tr:not([aria-hidden='true'])")
            count = len(rows)
        except Exception:
            count = 0
        if count == prev_count and count > 0:
            return
        prev_count = count
        time.sleep(poll)


def _is_valid_admin_table(df, min_expected_rows=15):
    """Reject AntD's empty-state placeholder scrape (1 row, every cell = 'Trống ...')."""
    if df.empty:
        return False
    if len(df) < min_expected_rows:
        return False
    first_row_text = " ".join(str(x) for x in df.iloc[0].tolist())
    if "Trống" in first_row_text:
        return False
    return True


def scrape_admin_table(min_expected_rows=15, max_attempts=4, retry_wait=3):
    """Pull the currently-displayed admin readiness table into a DataFrame.
    Retries if the scrape lands on AntD's transient empty-state placeholder
    instead of the fully-loaded table."""
    df = pd.DataFrame()

    for attempt in range(1, max_attempts + 1):
        wait_for_admin_loading_spinner_gone()
        wait_for_admin_table_rows(min_rows=1)
        wait_for_admin_table_stable()

        try:
            # Confirm the table DOM is actually mounted right now. AntD tables
            # can unmount/remount on a data refresh, so a check a moment ago
            # (wait_for_admin_table_stable) doesn't guarantee it's still there.
            WebDriverWait(driver, 5).until(
                EC.presence_of_element_located((By.CLASS_NAME, "ant-table-wrapper"))
            )
            header_html = driver.find_element(By.CSS_SELECTOR, ".ant-table-header table").get_attribute("outerHTML")
            body_html = driver.find_element(By.CSS_SELECTOR, ".ant-table-body table").get_attribute("outerHTML")
        except Exception as e:
            print(f"\n[!] Split table not found, falling back: {e}", flush=True)
            header_html = ""
            try:
                body_html = driver.find_element(By.CLASS_NAME, "ant-table-wrapper").get_attribute("outerHTML")
            except Exception as e2:
                # Table DOM wasn't present at all (mid re-render, or a real
                # load failure) - don't let this crash the whole script.
                # Treat it like any other incomplete scrape and retry.
                print(f"[!] Scrape attempt {attempt}/{max_attempts} found no table at all "
                      f"({e2}). Retrying in {retry_wait}s...", flush=True)
                time.sleep(retry_wait)
                continue

        thead = BeautifulSoup(header_html, "html.parser").find("thead")
        soup_body = BeautifulSoup(body_html, "html.parser")
        tbody = soup_body.find("tbody")

        if tbody:
            measure_row = tbody.find("tr", {"aria-hidden": "true"})
            if measure_row:
                measure_row.decompose()

        headers = build_headers(thead) if thead else None
        rows = parse_body(tbody) if tbody else []

        if headers:
            max_cols = len(headers)
            rows = [r + [""] * (max_cols - len(r)) for r in rows]
            df = pd.DataFrame(rows, columns=headers)
        else:
            df = pd.DataFrame(rows)

        if _is_valid_admin_table(df, min_expected_rows):
            return df

        print(f"[!] Scrape attempt {attempt}/{max_attempts} looks incomplete "
              f"({len(df)} rows) — likely caught the table's empty-state placeholder. "
              f"Retrying in {retry_wait}s...", flush=True)
        time.sleep(retry_wait)

    print(f"[!] Giving up after {max_attempts} attempts — returning last scrape "
          f"({len(df)} rows). Data may be incomplete.", flush=True)
    return df

def clean_data(df):
    rename_map = {
        # --- Newly Added Mappings ---
        "ĐƠN VỊ": "unit",
        "Trạng thái": "status",
        "Họ tên LĐP trực": "leaderName",
        "Số điện thoại LĐP trực": "leaderPhoneNumber",
        "Họ tên chỉ huy trực": "commanderName",
        "Số điện thoại chỉ huy trực": "commanderPhoneNumber",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Số phương tiện trực": "numberOfVehiclesOnDuty",
        "Thời gian tạo": "createdAt",
        "Thời gian cập nhật": "updatedAt",
        "Thao tác": "actions",
        
        # --- Previously Added Mappings ---
        "LỰC LƯỢNG - Tổng số CBCS": "totalNumberOfficers",
        "LỰC LƯỢNG - Số CBCS trực": "personnelOnDuty",
        "PHƯƠNG TIỆN HIỆN CÓ - Tổng số phương tiện": "totalNumberVehicles",
        "PHƯƠNG TIỆN HIỆN CÓ - Số phương tiện hoạt động": "vehiclesReady",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe chữa cháy": "fireTruck",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe thang": "aerialLadderTruck",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe cứu nạn, cứu hộ": "rescueTruck",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe trạm bơm": "firePumperTruck",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe chở nước": "waterTanker",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe chỉ huy chữa cháy, cứu nạn, cứu hộ": "commandVehicle",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe chở phương tiện": "equipmentTruck",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe chở quân": "armoredPersonnelCarrier",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe hút khói": "smokeExtractionVehicle",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe cứu thương": "ambulance",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xe trung tâm thông tin chỉ huy": "fireCommandVehicle",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Mô tô chữa cháy, cứu hộ, cứu thương": "fireMotorcycle",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Tàu chữa cháy": "fireboat",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Canô chữa cháy, cứu nạn, cứu hộ": "fireRescueBoat",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Xuồng cứu nạn, cứu hộ (có động cơ)": "rescueBoat",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Mô tô nước": "rescueJetSki",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Máy bơm chữa cháy (khiêng tay)": "firePump",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Máy bơm nổi chữa cháy": "floatingFirePump",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Robot chữa cháy, cứu nạn, cứu hộ": "firefightingRobot",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Phương tiện bay không người lái chữa cháy, cứu nạn, cứu hộ": "unmannedDrone", 
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Máy nạp khí sạch": "breathingAirCompressor",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Chất tạo bọt chữa cháy thông thường": "firefightingFoam",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Chất tạo bọt chữa cháy công nghệ CAFS": "cafsFoam",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Chất tạo bọt chữa cháy công nghệ 1-7": "penetratingFirefightingFoam",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Mặt nạ phòng độc cách ly": "selfContainedBreathingApparatus",
        "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI - PHƯƠNG TIỆN THƯỜNG TRỰC - Bộ đàm cầm tay VHF/UHF": "vhfUhfPortableRadio",
        "Ghi chú": "note"
    }
    
    # Rename the mapped columns; unmapped columns retain their original names
    df = df.rename(columns=rename_map)
    
    # Create the mapping for unit_id
    unit_id_map = {
        "Phòng Cảnh sát PCCC&CNCH Công an Thành phố Cần Thơ": "department_hq",
        "LÃNH ĐẠO PHÒNG PC07": "department_leader",
        "ĐỘI CÔNG TÁC CHỮA CHÁY VÀ CNCH": "team_commander_duty",
        "TRỰC BAN PC07": "duty_officer",
        "ĐỘI THAM MƯU": "staff_team",
        "ĐỘI CÔNG TÁC PHÒNG CHÁY": "fire_prevention_team",
        "ĐỘI HẬU CẦN": "logistics_team",
        "ĐỘI CHỮA CHÁY VÀ CNCH TRÊN SÔNG": "river_police_team",
        "ĐỘI CS PCCC VÀ CNCH TRÊN SÔNG - KHU VỰC SÓC TRĂNG": "river_soc_trang_team",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 1": "fire_rescue_zone_1",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 3": "fire_rescue_zone_3",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 4": "fire_rescue_zone_4",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 5": "fire_rescue_zone_5",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 6": "fire_rescue_zone_6",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 7": "fire_rescue_zone_7",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 8": "fire_rescue_zone_8",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 9": "fire_rescue_zone_9",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 10": "fire_rescue_zone_10",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 11": "fire_rescue_zone_11",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ 12": "fire_rescue_zone_12",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC CÁI TẮC": "fire_rescue_cai_tac",
        "ĐỘI CC VÀ CNCH KHU VỰC CÂY DƯƠNG": "fire_rescue_cay_duong",
        "ĐỘI CC VÀ CNCH KHU VỰC VỊ THANH": "fire_rescue_vi_thanh",
        "ĐỘI CC VÀ CNCH KHU VỰC SÓC TRĂNG": "fire_rescue_soc_trang",
        "ĐỘI CC và CNCH KV VĨNH CHÂU": "fire_rescue_vinh_chau",
        "ĐỘI CC VÀ CNCH KHU VỰC TRẦN ĐỀ": "fire_rescue_tran_de",
        "ĐỘI CC VÀ CNCH KHU VỰC NGÃ NĂM": "fire_rescue_nga_nam",
        "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC PHÚ TÂM": "fire_rescue_phu_tam"
    }

    if 'unit' in df.columns:
        # Clean the unit column from trailing/leading whitespaces (just in case)
        df['unit'] = df['unit'].astype(str).str.strip()
        
        # Apply the mapping to create the 'unit_id' series
        unit_id_series = df['unit'].map(unit_id_map)
        
        # Find the index of the 'unit' column
        unit_index = df.columns.get_loc('unit')
        
        # If 'unit_id' already exists (e.g., script runs multiple times), drop it first
        if 'unit_id' in df.columns:
            df = df.drop(columns=['unit_id'])
            
        # Insert 'unit_id' immediately after the 'unit' column (index + 1)
        df.insert(unit_index + 1, 'unit_id', unit_id_series)
        
    if 'commanderName' in df.columns:
        # First, find any '+' (with or without spaces around it) and replace it with ' - '
        df['commanderName'] = df['commanderName'].astype(str).str.replace(r'\s*\+\s*', ' - ', regex=True)
        
        # Convert to title case: capitalize first letter of each word, rest lowercase
        df['commanderName'] = df['commanderName'].str.title()
        
    return df

def scrawl_data():
    print("------------------------------------------------------------")
    print("SCRAPING DATA", flush=True)
    print("------------------------------------------------------------")
    """Log in as administrator and export the readiness table for today."""
    global driver
    open_browser(debug_comment=0)
    log_in("administrator", debug_comment=0)
    open_management_tab(debug_comment=0)
    wait = WebDriverWait(driver, 15)
    wait.until(EC.presence_of_element_located((By.CLASS_NAME, "ant-table-container")))
    
    # Scrape the table into a DataFrame
    df = scrape_admin_table()
    today_str = datetime.datetime.now().strftime("%Y%m%d")

    # Clean the data using your defined mapping
    df = clean_data(df)
    
    save_actual_duty(df, today_str)
    print(f"[✓] Scraped admin table: {len(df)} rows x {len(df.columns)} cols", flush=True)
    print(f"[✓] Saved: {ACTUAL_DUTY_XLSX_PATH} (date {_duty_date_label(today_str)})", flush=True)

    log_out(debug_comment=0)
    driver.quit()



# ── EMERGENCY MODE

def ask_emergency_mode():
    """Ask the operator whether to enable emergency mode (export even if units are missing)."""
    print("------------------------------------------------------------")
    print("EMERGENCY MODE")
    print("------------------------------------------------------------")
    print("Emergency mode: export the reports even if some units have not")
    print("created their schedule yet. Missing units are left blank.")
    while True:
        ans = input("Enable emergency mode? (y/n): ").strip().lower()
        if ans in ("y", "yes", "c", "co", "có", "1"):
            print("[!] Emergency mode ENABLED.")
            return True
        if ans in ("n", "no", "k", "khong", "không", "0"):
            print("[+] Emergency mode disabled (normal mode).")
            return False
        print("[-] Please answer y or n.")


def blank_incomplete_units(df):
    """
    df must be indexed by unit_id. A unit counts as 'missing' when its status
    does not start with 'Tạo' (e.g. 'Chưa tạo' or empty), i.e. it never created
    its schedule. Units created late ('Tạo trễ...') still have real data and are kept.
    All data columns of missing units are cleared. department_hq is never touched.
    Returns (df, set_of_missing_unit_ids).
    """
    if df.empty or "status" not in df.columns:
        return df, set()
    df = df.copy()
    status = df["status"].fillna("").astype(str).str.strip()
    idx = df.index.astype(str)
    missing_mask = (~status.str.startswith("Tạo")) & (idx != "department_hq") & (idx != "nan")
    missing_ids = set(idx[missing_mask])
    data_cols = [c for c in df.columns if c not in ("unit", "status")]
    if missing_mask.any() and data_cols:
        df.loc[missing_mask, data_cols] = pd.NA
    return df, missing_ids


# ── DESKTOP COPIES

def get_desktop_dir():
    """Return the user's Desktop folder (handles OneDrive-redirected Desktops)."""
    home = Path.home()
    candidates = [home / "Desktop"]
    for env in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        base = os.environ.get(env)
        if base:
            candidates.append(Path(base) / "Desktop")
    for c in candidates:
        if c.is_dir():
            return c
    return candidates[0]


def get_desktop_report_path(name_prefix, yyyymmdd, ext):
    """Return 'Desktop/Báo cáo ngày dd.mm.yyyy/<name_prefix> dd.mm.yyyy<ext>'."""
    yyyy, mm, dd = yyyymmdd[0:4], yyyymmdd[4:6], yyyymmdd[6:8]
    # Both reports go into one Desktop folder
    folder = get_desktop_dir() / f"Báo cáo ngày {dd}.{mm}.{yyyy}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{name_prefix} {dd}.{mm}.{yyyy}{ext}"


# ── SHORT REPORT

def _sr_get_value(dataframe, unit_id, col_name, default="?"):
    """Look up a single cell by unit_id (index) + column name from the new schema."""
    try:
        if dataframe.empty or unit_id not in dataframe.index or col_name not in dataframe.columns:
            return default
        val = dataframe.loc[unit_id, col_name]
        if isinstance(val, pd.Series):  # guard against duplicate unit_id rows
            val = val.iloc[0]
        if pd.isna(val):
            return default
        val_str = str(val).strip()
        if val_str in ("", "-"):
            return default
        return val_str
    except Exception:
        return default


def _sr_get_name(dataframe, unit_id, col_name="commanderName", default_name="?"):
    val = _sr_get_value(dataframe, unit_id, col_name, default_name)
    if val == default_name:
        return default_name
    return val.title()


def _sr_split_names(name_str):
    if name_str == "?":
        return [name_str]
    names = re.split(r'[,;+-]', name_str)
    names = [n.strip().title() for n in names if n.strip() != ""]
    names = [n for n in names if not _sr_is_title_only(n)]
    return names if names else ["?"]


def _sr_red_bold(run):
    run.font.color.rgb = RGBColor(255, 0, 0)
    run.bold = False
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')

def _sr_get_center_114(current_date_str, schedule_path=ENTRY_DATA_XLSX_PATH):
    """Read command_center_114/command_center_114_1 for today's date from daily_entry_data.xlsx (tab 'people')."""
    try:
        today_dmy = datetime.datetime.strptime(current_date_str, "%Y%m%d").strftime("%d/%m/%Y")
    except ValueError:
        return []

    if not os.path.exists(schedule_path):
        return []

    try:
        df = pd.read_excel(schedule_path, sheet_name=ENTRY_PEOPLE_SHEET, dtype=str)
    except Exception as e:
        print(f"[!] Error reading people sheet from {schedule_path}: {e}", flush=True)
        return []

    df.columns = df.columns.str.strip()
    if "date" not in df.columns:
        return []

    df["date"] = df["date"].astype(str).str.strip().apply(normalize_date)
    row = df[df["date"] == today_dmy]
    if row.empty:
        return []

    row = row.iloc[0]
    names = []
    for col in ("command_center_114", "command_center_114_1"):
        if col not in row.index:
            continue
        val = row[col]
        if pd.isna(val):
            continue
        val_str = str(val).strip()
        if val_str and val_str != "-":
            names.append(val_str)

    return names


def _sr_strip_diacritics(s):
    """Remove Vietnamese diacritics for loose name comparison (đ/Đ handled separately)."""
    s = unicodedata.normalize('NFD', str(s))
    s = ''.join(ch for ch in s if unicodedata.category(ch) != 'Mn')
    s = s.replace('đ', 'd').replace('Đ', 'D')
    return unicodedata.normalize('NFC', s)


_SR_PAREN_RE = re.compile(r'\([^)]*\)')
_SR_TIME_RANGE_RE = re.compile(r'(?i)từ\s*\d+h(?:\d{2})?\s*đến\s*\d+h(?:\d{2})?')


def _sr_strip_annotations(s):
    """
    Strip role/title suffixes in parentheses (e.g. '(Phó Đội Trưởng)') and
    shift time-range mentions (e.g. 'Từ 7H Đến 17H', parenthesized or not) —
    these are notes attached to a name, not part of the name itself, and
    shouldn't trigger a false discrepancy.
    """
    s = _SR_PAREN_RE.sub(' ', str(s))
    s = _SR_TIME_RANGE_RE.sub(' ', s)
    return re.sub(r'\s+', ' ', s).strip()


# Bare role/title labels that sometimes get entered on their own (no actual
# name attached) in place of a deputy/commander name, e.g. a second
# dash-separated "name" that is literally just "Phó Đội Trưởng" with nobody
# filled in. These must never be treated as a person.
_SR_TITLE_ONLY_PLACEHOLDERS = {
    "phó đội trưởng",
    # add more bare-title placeholders here if they show up for other units
}


def _sr_is_title_only(name):
    """True if `name` is just a role label (no actual person name), e.g. 'Phó Đội Trưởng'."""
    # Normalize BOTH sides the same way (no diacritics, casefolded), otherwise
    # "phó đội trưởng" (with accents) would never match _sr_norm_cmp's output.
    normalized_titles = {_sr_norm_cmp(t) for t in _SR_TITLE_ONLY_PLACEHOLDERS}
    return _sr_norm_cmp(name) in normalized_titles


def _sr_norm_cmp(s):
    """Normalize a string for loose comparison: strip annotations, diacritics, case and whitespace."""
    s = _sr_strip_annotations(s)
    s = _sr_strip_diacritics(s)
    return unicodedata.normalize("NFC", s).strip().casefold()


def _sr_style_run(run, rgb=None, bold=None, italic=None, highlight=None):
    if rgb is not None:
        run.font.color.rgb = rgb
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
    if highlight is not None:
        run.font.highlight_color = highlight


def _sr_write_value(paragraph, val, prefix=""):
    """Write '<prefix><val>' into the paragraph (value in red bold)."""
    if prefix:
        paragraph.add_run(prefix)
    _sr_red_bold(paragraph.add_run(val))


def short_report():
    print("------------------------------------------------------------")
    print("STARTING SHORT REPORT", flush=True)
    print("------------------------------------------------------------")

    current_date_str = datetime.datetime.today().strftime("%Y%m%d")
    target_xlsx_name = ACTUAL_DUTY_NAME
    df_loaded = load_actual_duty(current_date_str)

    print(f"[+] Processing short report: {current_date_str}", flush=True)

    if df_loaded is not None:
        try:
            df = df_loaded
            df.columns = df.columns.str.strip()
            if "unit_id" not in df.columns:
                print(f"[!] 'unit_id' column missing in {target_xlsx_name}.", flush=True)
                df = pd.DataFrame(columns=["unit_id"]).set_index("unit_id")
            else:
                df["unit_id"] = df["unit_id"].astype(str).str.strip()
                df = df.set_index("unit_id")
        except Exception as e:
            print(f"[!] Error reading {target_xlsx_name}: {e}", flush=True)
            return
    else:
        print(f"[!] Source data file not found for today ({target_xlsx_name}) — generating empty template.", flush=True)
        df = pd.DataFrame(columns=[
            "commanderName", "personnelOnDuty", "totalNumberVehicles",
            "numberOfVehiclesOnDuty", "note"
        ]).set_index(pd.Index([], name="unit_id"))

    missing_ids = set()
    if emergency_mode:
        df, missing_ids = blank_incomplete_units(df)
        if missing_ids:
            print(f"[!] Emergency mode: {len(missing_ids)} unit(s) missing -> left blank.", flush=True)
    TEAM_BLANK = "" if emergency_mode else "?"

    LEADER = _sr_get_name(df, "department_leader")
    COMMANDER = _sr_get_name(df, "team_commander_duty")
    DUTY = _sr_get_name(df, "duty_officer")

    def _team(label, unit_code, is_replaced):
        return (
            label,
            _sr_split_names(_sr_get_name(df, unit_code, default_name=TEAM_BLANK)),
            is_replaced,
        )

    TEAMS = [
        _team("1. Đội Tham mưu:", "staff_team", False),
        _team("2. Đội Công tác phòng cháy:", "fire_prevention_team", False),
        _team("3. Đội Hậu cần:", "logistics_team", True),
        _team("4. Đội CC và CNCH khu vực số 1:", "fire_rescue_zone_1", True),
        _team("5. Đội CC và CNCH khu vực số 3:", "fire_rescue_zone_3", True),
        _team("6. Đội CC và CNCH khu vực số 4:", "fire_rescue_zone_4", True),
        _team("7. Đội CC và CNCH khu vực số 5:", "fire_rescue_zone_5", True),
        _team("8. Đội CC và CNCH khu vực số 6:", "fire_rescue_zone_6", True),
        _team("9. Đội CC và CNCH khu vực số 7:", "fire_rescue_zone_7", True),
        _team("10. Đội CC và CNCH khu vực số 8:", "fire_rescue_zone_8", True),
        _team("11. Đội CC và CNCH khu vực số 9:", "fire_rescue_zone_9", True),
        _team("12. Đội CC và CNCH khu vực số 10:", "fire_rescue_zone_10", True),
        _team("13. Đội CC và CNCH khu vực số 11:", "fire_rescue_zone_11", True),
        _team("14. Đội CC và CNCH khu vực số 12:", "fire_rescue_zone_12", True),
        _team("15. Đội Cảnh sát PCCC và CNCH trên sông:", "river_police_team", True),
        _team("16. Đội CC và CNCH khu vực Trần Đề:", "fire_rescue_tran_de", True),
        _team("17. Đội CC và CNCH khu vực Sóc Trăng:", "fire_rescue_soc_trang", True),
        _team("18. Đội CC và CNCH khu vực Vĩnh Châu:", "fire_rescue_vinh_chau", True),
        _team("19. Đội CC và CNCH khu vực Cây Dương:", "fire_rescue_cay_duong", True),
        _team("20. Đội CC và CNCH khu vực Cái Tắc:", "fire_rescue_cai_tac", True),
        _team("21. Đội CC và CNCH khu vực Vị Thanh:", "fire_rescue_vi_thanh", True),
        _team("22. Đội CC và CNCH khu vực Ngã Năm:", "fire_rescue_nga_nam", True),
        _team("23. Đội CC và CNCH khu vực Phú Tâm:", "fire_rescue_phu_tam", True),
        _team("24. Đội CS PCCC và CNCH khu vực trên sông Sóc Trăng:", "river_soc_trang_team", True),
    ]

    HQ_UNIT_ID = "department_hq"
    PERSONNEL = _sr_get_value(df, HQ_UNIT_ID, "personnelOnDuty", default="?")
    TOTAL = _sr_get_value(df, HQ_UNIT_ID, "totalNumberVehicles", default="?")
    READY = _sr_get_value(df, HQ_UNIT_ID, "numberOfVehiclesOnDuty", default="?")
    RESERVE = _sr_get_value(df, HQ_UNIT_ID, "reserveVehicles", default="?")
    BROKEN = _sr_get_value(df, HQ_UNIT_ID, "brokenVehicles", default="?")
    REPAIR = _sr_get_value(df, HQ_UNIT_ID, "repairVehicles", default="?")

    year, month, day = current_date_str[0:4], current_date_str[4:6], current_date_str[6:8]
    start_date = datetime.date(int(year), int(month), int(day))
    end_date = start_date + datetime.timedelta(days=1)

    START_DAY, START_MONTH, START_YEAR = start_date.strftime("%d"), start_date.strftime("%m"), start_date.strftime("%Y")
    END_DAY, END_MONTH, END_YEAR = end_date.strftime("%d"), end_date.strftime("%m"), end_date.strftime("%Y")

    raw_center = _sr_get_center_114(current_date_str)
    CENTER = [n.title() for n in raw_center] if raw_center else ["?", "?"]

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    sec.left_margin = Cm(3)
    sec.right_margin = Cm(2)
    sec.top_margin = Cm(2)
    sec.bottom_margin = Cm(2)

    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st._element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
    st.font.size = Pt(14)

    def para():
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_after = Pt(3)
        return p

    def heading(txt):
        p = para()
        p.add_run(txt).bold = True

    for t in ["PHÒNG CẢNH SÁT PCCC VÀ CNCH", "PHÂN CÔNG TRỰC SẴN SÀNG CC VÀ CNCH"]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(t)
        r.bold = True
        r.font.size = Pt(14)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run("(Ca trực từ 07 giờ ngày ")
    r = p.add_run(START_DAY); _sr_red_bold(r)
    p.add_run(" tháng ")
    r = p.add_run(START_MONTH); _sr_red_bold(r)
    p.add_run(" năm ")
    r = p.add_run(START_YEAR); _sr_red_bold(r)
    p.add_run(" đến 07 giờ ngày ")
    r = p.add_run(END_DAY); _sr_red_bold(r)
    p.add_run(" tháng ")
    r = p.add_run(END_MONTH); _sr_red_bold(r)
    p.add_run(" năm ")
    r = p.add_run(END_YEAR); _sr_red_bold(r)
    p.add_run(")")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    b = p.add_run("Quân số trực sẵn sàng CC và CNCH: ")
    b.bold = True
    r = p.add_run(PERSONNEL); _sr_red_bold(r)
    p.add_run(" đ/c")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for lab, val in [
        ("Tổng số phương tiện: ", TOTAL),
        ("; Phương tiện thường trực: ", READY),
        ("; Dự bị: ", RESERVE),
        ("; Hỏng: ", BROKEN),
        ("; Sửa chữa: ", REPAIR),
    ]:
        b = p.add_run(lab); b.bold = True
        r = p.add_run(val); _sr_red_bold(r)

    heading("I. TRỰC CHỈ HUY CC VÀ CNCH")

    p1 = para()
    p1.add_run("1. Lãnh đạo phòng: Đ/c ")
    _sr_write_value(p1, LEADER)

    _roster = {}
    _roster_path = INPUT_DIR / "pc07_roster.json"
    if _roster_path.exists():
        try:
            _roster = json.loads(_roster_path.read_text(encoding="utf-8"))
        except Exception:
            _roster = {}
    vice_head_list = _roster.get("vice_head_list", [])
    head_name = _roster.get("head_name", "")
    if head_name and LEADER == head_name:
        p1.add_run(" – Trưởng phòng.")
    elif LEADER in vice_head_list:
        p1.add_run(" – P. Trưởng phòng.")

    p2 = para()
    p2.add_run("2. Chỉ huy Đội Công tác Chữa cháy và CNCH: Đ/c ")
    _sr_write_value(p2, COMMANDER)

    vice_commanders = _roster.get("vice_commanders", [])
    team_leader_name = _roster.get("team_leader_name", "")
    if team_leader_name and COMMANDER == team_leader_name:
        p2.add_run(" – Đội trưởng.")
    elif COMMANDER in vice_commanders:
        p2.add_run(" – P. Đội trưởng.")

    heading("II. TRỰC BAN PHÒNG")
    p = para()
    _sr_write_value(p, DUTY, prefix="- Đ/c ")

    heading("III. TRUNG TÂM 114")
    for n in CENTER:
        p = para()
        p.add_run("- Đ/c ")
        r = p.add_run(n); _sr_red_bold(r)

    heading("IV. TRỰC SẴN SÀNG CC, CNCH")
    for title, names, is_replaced in TEAMS:
        if not names or names == ["?"]:
            p = para()
            p.add_run(title + " Đ/c ")
            if emergency_mode:
                continue  # emergency mode: leave the missing team blank
            _sr_write_value(p, "?")
        elif len(names) == 1:
            p = para()
            p.add_run(title + " Đ/c ")
            _sr_write_value(p, names[0])
        else:
            para().add_run(title)
            for n in names:
                p = para()
                p.paragraph_format.left_indent = Cm(0.7)
                _sr_write_value(p, n, prefix="- Đ/c ")

    output_path = get_desktop_report_path("Báo ngắn gọn ngày", current_date_str, ".docx")
    doc.save(output_path)
    print(f"[>] Successfully generated: {output_path}", flush=True)



# ── DAILY REPORT

_DR_UNIT_ROWS_CONFIG = {
    6: ("Phòng Cảnh sát PCCC&CNCH Công an Thành phố Cần Thơ", "department_hq"),
    7: ("LÃNH ĐẠO PHÒNG PC07", "department_leader"),
    8: ("ĐỘI CTCC VÀ CNCH", "team_commander_duty"),
    12: ("TRỰC BAN", "duty_officer"),
    16: ("ĐỘI THAM MƯU", "staff_team"),
    20: ("ĐỘI CTPC", "fire_prevention_team"),
    24: ("ĐỘI HẬU CẦN", "logistics_team"),
    28: ("KV SỐ 1", "fire_rescue_zone_1"),
    32: ("KV SỐ 3", "fire_rescue_zone_3"),
    36: ("KV SỐ 4", "fire_rescue_zone_4"),
    40: ("KV SỐ 5", "fire_rescue_zone_5"),
    44: ("KV SỐ 6", "fire_rescue_zone_6"),
    48: ("KV SỐ 7", "fire_rescue_zone_7"),
    52: ("KV SỐ 8", "fire_rescue_zone_8"),
    56: ("KV SỐ 9", "fire_rescue_zone_9"),
    60: ("KV SỐ 10", "fire_rescue_zone_10"),
    64: ("KV SỐ 11", "fire_rescue_zone_11"),
    68: ("KV SỐ 12", "fire_rescue_zone_12"),
    72: ("KV TS-CT", "river_police_team"),
    76: ("KV SÓC TRĂNG", "fire_rescue_soc_trang"),
    80: ("KV TRẦN ĐỀ", "fire_rescue_tran_de"),
    84: ("KV CÂY DƯƠNG", "fire_rescue_cay_duong"),
    88: ("KV VĨNH CHÂU", "fire_rescue_vinh_chau"),
    92: ("KV CÁI TẮC", "fire_rescue_cai_tac"),
    96: ("KV VỊ THANH", "fire_rescue_vi_thanh"),
    100: ("KV NGÃ NĂM", "fire_rescue_nga_nam"),
    104: ("KV PHÚ TÂM", "fire_rescue_phu_tam"),
    108: ("KV ST-TS", "river_soc_trang_team"),
}

_DR_VEHICLE_COLUMNS = [
    "fireTruck", "aerialLadderTruck", "rescueTruck", "firePumperTruck", "waterTanker",
    "commandVehicle", "equipmentTruck", "armoredPersonnelCarrier", "smokeExtractionVehicle",
    "ambulance", "fireCommandVehicle", "fireMotorcycle", "fireboat", "fireRescueBoat",
    "rescueBoat", "rescueJetSki", "firePump", "floatingFirePump", "firefightingRobot",
    "unmannedDrone", "breathingAirCompressor", "firefightingFoam", "cafsFoam",
    "penetratingFirefightingFoam", "selfContainedBreathingApparatus", "vhfUhfPortableRadio",
]


def daily_report():
    print("------------------------------------------------------------")
    print("STARTING DAILY REPORT", flush=True)
    print("------------------------------------------------------------")
    current_date_str = datetime.datetime.today().strftime("%Y%m%d")
    target_xlsx_name = ACTUAL_DUTY_NAME
    df_loaded = load_actual_duty(current_date_str)

    if df_loaded is not None:
        print(f"[~] Processing generation: {target_xlsx_name} ({current_date_str})...", flush=True)
        try:
            df_schedule = df_loaded
            df_schedule.columns = df_schedule.columns.str.strip()
            if "unit_id" not in df_schedule.columns:
                print(f"[!] 'unit_id' column missing in {target_xlsx_name}.", flush=True)
                df_schedule = pd.DataFrame(columns=["unit_id"]).set_index("unit_id")
            else:
                df_schedule["unit_id"] = df_schedule["unit_id"].astype(str).str.strip()
                df_schedule = df_schedule.set_index("unit_id")
        except Exception as e:
            print(f"[!] Error reading {target_xlsx_name}: {e}", flush=True)
            df_schedule = pd.DataFrame(columns=["unit_id"]).set_index("unit_id")
    else:
        print(f"[!] Source data file not found for today ({target_xlsx_name}).", flush=True)
        print("[~] Generating an empty template to export a sample report.", flush=True)
        df_schedule = pd.DataFrame(columns=["unit_id"]).set_index("unit_id")

    missing_ids = set()
    if emergency_mode:
        df_schedule, missing_ids = blank_incomplete_units(df_schedule)
        if missing_ids:
            print(f"[!] Emergency mode: {len(missing_ids)} unit(s) missing -> left blank.", flush=True)

    suffix = current_date_str
    if len(suffix) == 8 and suffix.isdigit():
        yyyy, mm, dd = suffix[0:4], suffix[4:6], suffix[6:8]
        try:
            curr_date = pd.to_datetime(suffix, format='%Y%m%d')
            next_date = curr_date + pd.Timedelta(days=1)
            next_yyyy, next_mm, next_dd = next_date.strftime('%Y'), next_date.strftime('%m'), next_date.strftime('%d')
            ca_truc_text = f"(Ca trực từ 07 giờ ngày {dd} tháng {mm} năm {yyyy} đến 07 giờ ngày {next_dd} tháng {next_mm} năm {next_yyyy})"
        except Exception:
            ca_truc_text = f"(Ca trực từ 07 giờ ngày {dd} tháng {mm} năm {yyyy} đến 07 giờ ngày ? tháng ? năm ?)"
    else:
        ca_truc_text = "(Ca trực từ 07 giờ ngày ? tháng ? năm ? đến 07 giờ ngày ? tháng ? năm ?)"

    wb = Workbook()
    ws = wb.active
    ws.title = "Phân công trực"
    ws.sheet_format.defaultRowHeight = 22

    ws.column_dimensions['A'].width = 25
    ws.column_dimensions['B'].width = 22
    ws.column_dimensions['C'].width = 13

    HQ_UNIT_ID = "department_hq"
    qs_tong = _sr_get_value(df_schedule, HQ_UNIT_ID, "personnelOnDuty", "?")
    pt_tong = _sr_get_value(df_schedule, HQ_UNIT_ID, "totalNumberVehicles", "?")
    pt_tt = _sr_get_value(df_schedule, HQ_UNIT_ID, "numberOfVehiclesOnDuty", "?")

    inline_font_bold = InlineFont(rFont='Times New Roman', b=True, sz=11)
    inline_font_normal = InlineFont(rFont='Times New Roman', b=False, sz=11)

    rich_text = CellRichText(
        TextBlock(inline_font_bold, "PHÒNG CẢNH SÁT PCCC VÀ CNCH\nPHÂN CÔNG TRỰC SẴN SÀNG CC và CNCH\n"),
        TextBlock(inline_font_normal, f"{ca_truc_text}\n"
                                      f"Quân số trực sẵn sàng CC và CNCH: {qs_tong} đ/c\n"
                                      f"Tổng số phương tiện: {pt_tong}; Phương tiện thường trực: {pt_tt}; Dự bị: ?; Hỏng: ?; Sửa chữa: ?")
    )
    ws['A1'] = rich_text
    ws.merge_cells('A1:AH1')
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    ws.row_dimensions[1].height = 80

    headers = {
        'A3': "ĐƠN VỊ", 'B3': "Họ tên Lãnh đạo/Chỉ huy trực/Cán bộ, chiến sĩ", 'C3': "Số điện thoại Lãnh đạo/Chỉ huy trực",
        'D3': "LỰC LƯỢNG", 'D4': "Tổng số CBCS", 'E4': "Số CBCS trực",
        'F3': "PHƯƠNG TIỆN HIỆN CÓ", 'F4': "Tổng số phương tiện", 'G4': "Số phương tiện hoạt động",
        'H3': "PHƯƠNG TIỆN CHỮA CHÁY, CNCH CƠ GIỚI", 'H4': "PHƯƠNG TIỆN THƯỜNG TRỰC", 'H5': "Số phương tiện trực"
    }
    for cell_ref, text in headers.items():
        ws[cell_ref] = text

    sub_headers = [
        "Xe chữa cháy", "Xe thang", "Xe cứu nạn, cứu hộ", "Xe trạm bơm", "Xe chở nước",
        "Xe chỉ huy chữa cháy, cứu nạn, cứu hộ", "Xe chở phương tiện", "Xe chở quân", "Xe hút khói",
        "Xe cứu thương", "Xe trung tâm thông tin chỉ huy", "Mô tô chữa cháy, cứu hộ, cứu thương",
        "Tàu chữa cháy", "Canô chữa cháy, cứu nạn, cứu hộ", "Xuồng cứu nạn, cứu hộ (có động cơ)",
        "Mô tô nước", "Máy bơm chữa cháy (khiêng tay)", "Máy bơm nổi chữa cháy", "Robot chữa cháy, cứu nạn, cứu hộ",
        "Phương tiện bay không người lái chữa cháy, cứu nạn, cứu hộ", "Máy nạp khí sạch",
        "Chất tạo bọt chữa cháy thông thường", "Chất tạo bọt chữa cháy công nghệ CAFS",
        "Chất tạo bọt chữa cháy công nghệ 1-7", "Mặt nạ phòng độc cách ly", "Bộ đàm cầm tay VHF/UHF"
    ]

    column_map = {
        'B': 'commanderName',
        'C': 'commanderPhoneNumber',
        'D': 'totalNumberOfficers',
        'E': 'personnelOnDuty',
        'F': 'totalNumberVehicles',
        'G': 'vehiclesReady',
        'H': 'numberOfVehiclesOnDuty',
    }

    for idx, sh in enumerate(sub_headers):
        if idx < 18:
            col_letter = chr(ord('I') + idx)
        else:
            col_letter = f"A{chr(ord('A') + idx - 18)}"
        ws[f"{col_letter}5"] = sh
        column_map[col_letter] = _DR_VEHICLE_COLUMNS[idx]

    merge_lists = ['A3:A5', 'B3:B5', 'C3:C5', 'D3:E3', 'D4:D5', 'E4:E5', 'F3:G3', 'F4:F5', 'G4:G5', 'H3:AH3', 'H4:AH4', 'A6:C6']
    for cell_range in merge_lists:
        ws.merge_cells(cell_range)

    ws.row_dimensions[3].height = 28
    ws.row_dimensions[4].height = 28
    ws.row_dimensions[5].height = 120

    rows_with_multiple_soldiers = set()

    # Now every unit from Row 8 to 108 follows the exact same 4-row structure
    unit_starts = list(range(8, 112, 4)) 
    truc_ban_rows = [k + 1 for k in unit_starts]
    hong_rows = [k + 2 for k in unit_starts]
    ghi_chu_rows = [k + 3 for k in unit_starts]

    LAST_DATA_ROW = 111  # The last ghi-chú row of the final block

    for r in range(6, LAST_DATA_ROW + 1):
        if r in _DR_UNIT_ROWS_CONFIG:
            display_name, unit_id = _DR_UNIT_ROWS_CONFIG[r]
            ws[f'A{r}'] = display_name

            if unit_id == "department_hq":
                # A6:C6 is merged — skip B/C individual writes, only fill D onward
                for col_letter, field_name in column_map.items():
                    if col_letter in ('B', 'C'):
                        continue
                    default_val = "0"
                    cell_value = _sr_get_value(df_schedule, unit_id, field_name, default=default_val)

                    if cell_value.endswith(".0"):
                        cell_value = cell_value[:-2]

                    cell = ws[f"{col_letter}{r}"]
                    cell.value = cell_value
                continue

            for col_letter, field_name in column_map.items():
                unit_blank = emergency_mode and (unit_id in missing_ids or unit_id not in df_schedule.index)
                default_val = "" if unit_blank else ("0" if col_letter >= 'D' else "")
                cell_value = _sr_get_value(df_schedule, unit_id, field_name, default=default_val)

                if cell_value.endswith(".0"):
                    cell_value = cell_value[:-2]

                if col_letter == 'C' and cell_value.isdigit() and not cell_value.startswith('0'):
                    cell_value = '0' + cell_value

                if field_name == "commanderName" and cell_value not in ("", "0"):
                    parts = [p.strip() for p in re.split(r'[,;+-]', cell_value) if p.strip()]
                    parts = [p for p in parts if not _sr_is_title_only(p)]
                    if parts:
                        cell_value = " - ".join(parts)

                cell = ws[f"{col_letter}{r}"]
                cell.value = cell_value

                if col_letter in ['B', 'C']:
                    cell.number_format = '@'

                if col_letter == 'B' and any(x in cell_value for x in ['-', ',']):
                    rows_with_multiple_soldiers.add(r)

        elif r in truc_ban_rows:
            base_k = r - 1
            unit_index = (base_k - 8) // 4
            target_row = 2 + (unit_index * 3)  # Row in sheet 2
            ws[f'A{r}'] = f"='Thông tin phụ'!C{target_row}"
            ws.merge_cells(f'A{r}:AH{r}')

        elif r in hong_rows:
            base_k = r - 2
            unit_index = (base_k - 8) // 4
            target_row = 3 + (unit_index * 3)  # Row in sheet 2
            ws[f'A{r}'] = f"='Thông tin phụ'!C{target_row}"
            ws.merge_cells(f'A{r}:AH{r}')

        elif r in ghi_chu_rows:
            base_k = r - 3
            unit_index = (base_k - 8) // 4
            target_row = 4 + (unit_index * 3)  # Row in sheet 2
            ws[f'A{r}'] = f"='Thông tin phụ'!C{target_row}"
            ws.merge_cells(f'A{r}:AH{r}')

    unit_rows = set(_DR_UNIT_ROWS_CONFIG.keys())

    for r in range(6, LAST_DATA_ROW + 1):
        if r in rows_with_multiple_soldiers:
            ws.row_dimensions[r].height = 40
        elif r in unit_rows:
            ws.row_dimensions[r].height = 28
        else:
            ws.row_dimensions[r].height = 26

    SIGNATURE_ROW = LAST_DATA_ROW + 2  # one blank spacer row, then signatures
    ws.row_dimensions[SIGNATURE_ROW].height = 24
    font_sig = Font(name="Times New Roman", bold=True, size=11)
    ws[f'A{SIGNATURE_ROW}'] = "TRỰC LÃNH ĐẠO PHÒNG"
    ws.merge_cells(f'A{SIGNATURE_ROW}:C{SIGNATURE_ROW}')
    ws[f'O{SIGNATURE_ROW}'] = "TRỰC BAN ĐƠN VỊ"
    ws.merge_cells(f'O{SIGNATURE_ROW}:R{SIGNATURE_ROW}')
    ws[f'AE{SIGNATURE_ROW}'] = "CÁN BỘ LẬP DANH SÁCH"
    ws.merge_cells(f'AE{SIGNATURE_ROW}:AH{SIGNATURE_ROW}')

    for ref in [f'A{SIGNATURE_ROW}', f'O{SIGNATURE_ROW}', f'AE{SIGNATURE_ROW}']:
        ws[ref].font = font_sig
        ws[ref].alignment = Alignment(horizontal='center', vertical='center')

    thin_side = Side(border_style="thin", color="000000")
    thick_side = Side(border_style="medium", color="000000")

    for row in range(3, LAST_DATA_ROW + 1):
        for col in range(1, 35):
            ws.cell(row=row, column=col).border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    def apply_block_border(start_r, end_r):
        for r in range(start_r, end_r + 1):
            for col in range(1, 35):
                cell = ws.cell(row=r, column=col)
                left = thick_side if col == 1 else cell.border.left
                right = thick_side if col == 34 else cell.border.right
                top = thick_side if r == start_r else cell.border.top
                bottom = thick_side if r == end_r else cell.border.bottom
                cell.border = Border(left=left, right=right, top=top, bottom=bottom)

    blocks = [
        (3, 5), (6, 6), (7, 7)
    ] + [(r, r + 3) for r in unit_starts]

    for b_start, b_end in blocks:
        if b_end <= LAST_DATA_ROW:
            apply_block_border(b_start, b_end)

    for row in range(3, SIGNATURE_ROW + 1):
        for col in range(1, 35):
            cell = ws.cell(row=row, column=col)

            if row in [3, 4, 5, SIGNATURE_ROW] or (col == 1 and row in unit_rows):
                is_bold = True
            else:
                is_bold = False

            current_size = cell.font.size if (cell.font and cell.font.size) else 11
            cell.font = Font(name="Times New Roman", bold=is_bold, size=current_size)

            if 6 <= row <= LAST_DATA_ROW:
                in_left_merge = False
                for merged_range in ws.merged_cells.ranges:
                    min_col, min_row, max_col, max_row = merged_range.bounds
                    if min_col == 1 and min_row <= row <= max_row and min_col <= col <= max_col:
                        in_left_merge = True
                        break

                if col == 1 or in_left_merge:
                    cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
                else:
                    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            elif row in [3, 4, 5]:
                cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    # ---------------------------------------------------------
    # CREATE THE "Thông tin phụ" SHEET
    # ---------------------------------------------------------
    ws2 = wb.create_sheet(title="Thông tin phụ")
    
    # Adjust column widths for better reading
    ws2.column_dimensions['A'].width = 35
    ws2.column_dimensions['B'].width = 15
    ws2.column_dimensions['C'].width = 120

    # 1. Add headers
    headers_ws2 = ["ĐƠN VỊ", "LOẠI THÔNG TIN", "NỘI DUNG"]
    for col_num, header_title in enumerate(headers_ws2, 1):
        cell = ws2.cell(row=1, column=col_num, value=header_title)
        cell.font = Font(name="Times New Roman", bold=True, size=12)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    row_idx = 2
    # Iterate through all units starting from row 8 (skip HQ and Leader)
    for r_idx in sorted(_DR_UNIT_ROWS_CONFIG.keys()):
        if r_idx < 8:
            continue
            
        display_name, unit_id = _DR_UNIT_ROWS_CONFIG[r_idx]
        unit_blank = emergency_mode and (unit_id in missing_ids or unit_id not in df_schedule.index)
        note_val = _sr_get_value(df_schedule, unit_id, "note", default="" if unit_blank else "Không")

        # Row 1: Nhân sự
        ws2.cell(row=row_idx, column=1, value=display_name)
        ws2.cell(row=row_idx, column=2, value="Nhân sự")
        ws2.cell(row=row_idx, column=3, value="     - Trực ban: 00 | Trực thông tin: 00 | Làm hành chính: 00 | Đi công tác: 00 | Đi học: 00 | Nghỉ phép năm: 00 | Bệnh: 00 | Nghỉ bù: 00 | Khác: 00")
        row_idx += 1

        # Row 2: Phương tiện
        ws2.cell(row=row_idx, column=1, value=display_name)
        ws2.cell(row=row_idx, column=2, value="Phương tiện")
        ws2.cell(row=row_idx, column=3, value="     * Tình trạng phương tiện: Hỏng: 00; Sửa chữa: 00; Dự bị: 00, Khác: 00")
        row_idx += 1

        # Row 3: Ghi chú
        ws2.cell(row=row_idx, column=1, value=display_name)
        ws2.cell(row=row_idx, column=2, value="Ghi chú")
        ws2.cell(row=row_idx, column=3, value=f"     Ghi chú: {note_val}")
        row_idx += 1

    # Apply basic borders/fonts/alignment to the new sheet data
    for r in range(2, row_idx):
        for c in range(1, 4):
            cell = ws2.cell(row=r, column=c)
            cell.font = Font(name="Times New Roman", size=11)
            cell.border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
            
            # Center the first two columns, left-align the long text column
            if c in [1, 2]:
                cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            else:
                cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
    # ---------------------------------------------------------

    output_filename = get_desktop_report_path("Báo cáo ngày", suffix, ".xlsx")
    wb.save(output_filename)
    print(f"[✓] Successfully generated: {output_filename}", flush=True)


def check_status_complete(date_str):
    """
    Reads that day's rows from actual_duty.xlsx (date_str = 'YYYYMMDD') and checks if
    the required units have their status marked as 'Tạo đúng giờ'.
    """
    df = load_actual_duty(date_str)
    if df is None:
        return False

    required_units = [
        "department_leader",
        "team_commander_duty",
        "staff_team",
        "duty_officer",
        "logistics_team"
    ]
    
    for unit in required_units:
        # Find the row corresponding to the unit_id
        row = df[df['unit_id'] == unit]
        
        # If the unit isn't in the table at all, it's not complete
        if row.empty:
            return False
            
        # Check the status
        status = str(row.iloc[0]['status']).strip()
        if status != "Tạo đúng giờ":
            return False
            
    return True


def check_all_units_complete(date_str):
    """
    Reads that day's rows from actual_duty.xlsx (date_str = 'YYYYMMDD') and checks if ALL units
    (except 'department_hq') have their status marked as 'Tạo đúng giờ'.
    Prints a table of incomplete units if any are found.
    """
    df = load_actual_duty(date_str)
    if df is None:
        print(f"[!] No data for {date_str} in {ACTUAL_DUTY_NAME}")
        return False

    # Filter out department_hq
    df_filtered = df[df['unit_id'] != 'department_hq'].copy()
    
    # If the dataframe is empty after filtering, something is wrong with the data
    if df_filtered.empty:
        print("[!] No units found in the data.")
        return False
        
    # Clean the status column to avoid matching errors due to whitespace or NaN
    df_filtered['status'] = df_filtered['status'].fillna("Chưa tạo").astype(str).str.strip()
    
    # Filter for rows where status is NOT "Tạo đúng giờ"
    incomplete_units = df_filtered[df_filtered['status'] != "Tạo đúng giờ"]
    
    if incomplete_units.empty:
        return True
    else:
        print("\n" + "="*70)
        print("[!] The following units have NOT completed their schedule:")
        print("="*70)
        
        # Select columns to display in the terminal
        display_cols = []
        if 'unit' in incomplete_units.columns:
            display_cols.append('unit')
        elif 'unit_id' in incomplete_units.columns:
            display_cols.append('unit_id')
            
        display_cols.append('status')
        
        # Print the dataframe table without the index numbers
        print(incomplete_units[display_cols].to_string(index=False))
        print("="*70 + "\n")
        
        return False

def is_within_allowed_time():
    """Only permit running between ALLOWED_START_TIME and ALLOWED_END_TIME."""
    now = datetime.datetime.now().time()
    start = ALLOWED_START_TIME
    end = ALLOWED_END_TIME
    return start <= now <= end


# ── UNATTENDED / SCHEDULED-TASK SETTINGS ──
# When run with no one at the keyboard (e.g. Windows Task Scheduler), the
# script must never block on input(). Emergency mode is therefore no longer
# asked interactively — it switches itself on automatically once it's past
# this cutoff time, and stays off (normal retry-until-done behaviour) before it.
EMERGENCY_CUTOFF_TIME = datetime.time(8, 30)
UNATTENDED = True  # set False to restore the interactive password-bypass prompt

# Master switch for automatic emergency mode.
#   False -> emergency mode is NEVER turned on automatically; the script keeps
#            waiting until every unit has created its schedule (or the deadline).
#   True  -> emergency mode switches itself ON after EMERGENCY_CUTOFF_TIME.
AUTO_EMERGENCY = False

# Ask the operator (y/n) at startup whether to enable emergency mode.
# When True, this choice is final: it overrides AUTO_EMERGENCY and is never
# changed automatically by the clock.
ASK_EMERGENCY = True

# Khung giờ cho phép chạy: từ ALLOWED_START_TIME đến ALLOWED_END_TIME.
# Quá ALLOWED_END_TIME thì script bỏ cuộc và thoát.
ALLOWED_START_TIME = datetime.time(7, 5)
ALLOWED_END_TIME = datetime.time(22, 0)


def determine_emergency_mode():
    """Emergency mode only turns on automatically when AUTO_EMERGENCY is True and the cutoff time has passed."""
    if not AUTO_EMERGENCY:
        return False
    return datetime.datetime.now().time() >= EMERGENCY_CUTOFF_TIME


def is_past_deadline():
    return datetime.datetime.now().time() > ALLOWED_END_TIME


if __name__ == "__main__":
    print("------------------------------------------------------------")
    print("TIME WINDOW CHECK")
    print("------------------------------------------------------------")
    if not is_within_allowed_time():
        now_str = datetime.datetime.now().strftime("%H:%M:%S")
        print(f"[-] Current time is {now_str}. This script may only run between "
              f"{ALLOWED_START_TIME.strftime('%H:%M')} and {ALLOWED_END_TIME.strftime('%H:%M')}.")
        if UNATTENDED:
            print("[-] Unattended mode: no one to enter a bypass password -> exiting without running.")
            print("------------------------------------------------------------")
            sys.exit()
        print("------------------------------------------------------------")
        print("ENTER PASSWORD")
        print("------------------------------------------------------------")
        while True:
            user_pwd = input("Enter bypass password (or type '/exit' to quit): ")
            if user_pwd == "/exit" or user_pwd == "/exist":
                print("[-] Exiting program manually.")
                sys.exit()
            _bypass = os.environ.get("PC07_BYPASS_PASSWORD", "").strip()
            if _bypass and user_pwd == _bypass:
                print("[+] Password accepted. Bypassing time lock...")
                break
            else:
                print("[-] Incorrect password. Please try again.")
    else:
        print(f"[+] Current time is within allowed window "
              f"({ALLOWED_START_TIME.strftime('%H:%M')}-{ALLOWED_END_TIME.strftime('%H:%M')}). Proceeding...")

    # Task Scheduler đặt UNATTENDED=1: không hỏi y/n (không có người trả lời), dùng AUTO_EMERGENCY.
    if ASK_EMERGENCY and os.environ.get("UNATTENDED", "").strip() != "1":
        emergency_mode = ask_emergency_mode()
    else:
        emergency_mode = determine_emergency_mode()
        if UNATTENDED:
            if AUTO_EMERGENCY:
                print(f"[~] Unattended mode: emergency mode starts {'ON' if emergency_mode else 'OFF'} "
                      f"(auto-switches ON past {EMERGENCY_CUTOFF_TIME.strftime('%H:%M')}).")
            else:
                print("[~] Unattended mode: emergency mode is OFF (AUTO_EMERGENCY = False). "
                      "Will wait until all units have created their schedule.")
        else:
            emergency_mode = ask_emergency_mode()

    get_weekly_schedule()
    # ... rest of your existing while-True monitoring loop unchanged
    
    print("Starting continuous monitoring (checks every 5 minutes)...")
    print("\n")

    while True:
        if UNATTENDED and not ASK_EMERGENCY:
            emergency_mode = determine_emergency_mode()
        today_str = datetime.datetime.now().strftime("%Y%m%d")
        max_retries = 3
        attempts = 0
        scrawl_data()
        print("\n")
        while not check_status_complete(today_str) and attempts < max_retries:
            print("------------------------------------------------------------")
            print(f"[!] [Ours] Not all units created (Attempt {attempts + 1}/{max_retries})...")
            print("------------------------------------------------------------")
            import_schedule()
            print("\n")
            print("------------------------------------------------------------")
            print("[~] [Ours] Re-scraping data to verify status...")
            print("------------------------------------------------------------")
            scrawl_data()
            attempts += 1
            print("\n")

        if check_all_units_complete(today_str):
            print("------------------------------------------------------------")
            print("[+] [All] All units created")
            print("------------------------------------------------------------")
            short_report()
            daily_report()
            print("\n")
            print("------------------------------------------------------------")
            print("[✓] TASK FULLY COMPLETED!")
            print("------------------------------------------------------------")
            break
        elif emergency_mode:
            print("------------------------------------------------------------")
            print("[!] [EMERGENCY] Not all units created -> exporting anyway (missing units left blank)")
            print("------------------------------------------------------------")
            short_report()
            daily_report()
            print("\n")
            print("------------------------------------------------------------")
            print("[✓] EMERGENCY EXPORT COMPLETED!")
            print("------------------------------------------------------------")
            break
        else:
            print("------------------------------------------------------------")
            print("[-] [All] Not all units created")
            print("------------------------------------------------------------")
            if is_past_deadline():
                print(f"[-] Past {ALLOWED_END_TIME.strftime('%H:%M')} and not all units created. "
                      f"Giving up without exporting (emergency mode is OFF).")
                break
            print("[zZz] Sleeping for 5 minutes before checking again...\n")
            time.sleep(300)









