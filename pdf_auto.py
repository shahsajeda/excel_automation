import os
import time
import re
import pdfplumber
import gspread
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from plyer import notification
from tkinter import Tk, Button, Label, StringVar, OptionMenu

# ======= Google Sheet setup =======
gc = gspread.service_account(filename='credentials.json')
sheet = gc.open("PolicyData").sheet1

# ======= Downloads folder =======
DOWNLOAD_FOLDER = os.path.join(os.path.expanduser("~"), "Downloads")

def extract_policy_data(pdf_path):
    data = {
        'Policy No': '',
        'Customer Name': '',
        'Registration No': '',
        'Vehicle Make / Usage Type': '',
        'Date': '',
        'Total Premium': '',
        'Net Premium': '',
        'Company': ''
    }
    
    try:
        with pdfplumber.open(pdf_path) as pdf:
            text = ""
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"

            # ===== ICICI LOMBARD =====
            if "ICICI Lombard" in text or "ICICI LOMBARD" in text:
                data['Company'] = "ICICI"
                
                # Policy No: 3004/A/410648185/00/B00
                policy_match = re.search(r'Policy No[:\.\s]+(\d+/[A-Z]/\d+/\d+/[A-Z]\d+)', text)
                if policy_match:
                    data['Policy No'] = policy_match.group(1).strip()
                
                # Name: HARI VISHWAKARMA
                name_match = re.search(r'Name of the Insured[:\s]+([A-Z\s\.]+?)(?:\s+Period|\n)', text)
                if not name_match:
                    name_match = re.search(r'Dear\s+([A-Z\s\.]+?),', text)
                if name_match:
                    data['Customer Name'] = name_match.group(1).strip()
                
                # Registration: MH02DQ0062
                reg_match = re.search(r'Vehicle Registration No[:\.\s]+([A-Z]{2}\d{2}[A-Z]{2}\d{4})', text)
                if reg_match:
                    data['Registration No'] = reg_match.group(1).strip()
                
                # FIXED: Vehicle Make/Model from the table - extract "HYUNDAI / SANTRO XING GL 5STR"
                # This appears in "Vehicle Make / Model" row in the Risk Assumption Letter
                make_match = re.search(r'Vehicle Make / Model[:\s]+([A-Z\s/]+?)(?:\s+RTO City|\n)', text)
                if not make_match:
                    # Try alternate pattern from the certificate table
                    make_match = re.search(r'Make\s+Vehicle SubClass\s+Model[^\n]+\n[^\n]+\n([A-Z]+)\s+[^\n]+\s+([A-Z\s]+)', text)
                    if make_match:
                        data['Vehicle Make / Usage Type'] = f"{make_match.group(1)} {make_match.group(2)} / CITY METER TAXI"
                
                if not data['Vehicle Make / Usage Type']:
                    # Fallback: Extract from "HYUNDAI / SANTRO XING GL 5STR" pattern
                    make_match = re.search(r'(HYUNDAI|MARUTI|TATA|MAHINDRA)\s*/\s*([A-Z\s]+?)(?:\s+MAHARASHTRA|\s+\d+)', text)
                    if make_match:
                        vehicle = f"{make_match.group(1)} / {make_match.group(2).strip()}"
                        # Add usage type
                        usage_match = re.search(r'Vehicle Usage[:\s]+([A-Z\s]+)', text)
                        if usage_match:
                            vehicle += f" / {usage_match.group(1).strip()}"
                        data['Vehicle Make / Usage Type'] = vehicle
                
                # Date: Oct 02, 2025
                date_match = re.search(r'Period of Insurance[:\s]+([A-Za-z]{3}\s+\d{2},\s+\d{4})', text)
                if date_match:
                    data['Date'] = date_match.group(1)
                
                # Total Premium: 14,115.00
                total_match = re.search(r'Total Premium Payable In\s+[₹`]\s*([\d,]+\.?\d*)', text)
                if total_match:
                    data['Total Premium'] = total_match.group(1).replace(",", "")
                
                # Net Premium: 11,962.00 (Total Liability Premium)
                net_match = re.search(r'Total Liability Premium\s+([\d,]+\.?\d*)', text)
                if net_match:
                    data['Net Premium'] = net_match.group(1).replace(",", "")

            # ===== RELIANCE =====
            elif "Reliance General Insurance" in text or "Reliance" in text:
                data['Company'] = "Reliance"
                
                # Policy Number: 110322523380144217
                policy_match = re.search(r'Policy Number[:\s]+(\d+)', text)
                if policy_match:
                    data['Policy No'] = policy_match.group(1).strip()
                
                # Insured Name: Mr. HINDURAO BALU YADAV
                name_match = re.search(r'Insured Name[:\s]+(?:Mr\.|Mrs\.|Ms\.)?\s*([A-Z\s\.]+?)(?:\s+Period|\n)', text)
                if not name_match:
                    name_match = re.search(r'Dear\s+(?:Mr\.|Mrs\.|Ms\.)?\s*([A-Z\s\.]+?)(?:\n|,)', text)
                if name_match:
                    data['Customer Name'] = name_match.group(1).strip()
                
                # Registration No: MH03AT3882
                reg_match = re.search(r'Registration No[:\.\s]+([A-Z]{2}\d{2}[A-Z]{2}\d{4})', text)
                if reg_match:
                    data['Registration No'] = reg_match.group(1).strip()
                
                # Make / Model + Usage Type
                make_match = re.search(r'Make / Model & Variant[:\s]+([A-Z\s]+?)(?:\s+CC|\n)', text)
                usage_match = re.search(r'Vehicle Usage Type[:\s]+([A-Za-z\-]+)', text)
                vehicle_info = ""
                if make_match:
                    vehicle_info = make_match.group(1).strip()
                if usage_match:
                    usage = usage_match.group(1).strip()
                    vehicle_info += " / " + usage if vehicle_info else usage
                data['Vehicle Make / Usage Type'] = vehicle_info
                
                # Date: 01-Oct-2025
                date_match = re.search(r'From.*?on\s+(\d{2}-[A-Za-z]{3}-\d{4})', text)
                if date_match:
                    data['Date'] = date_match.group(1)
                
                # FIXED: Total Premium - Look for the exact format in Premium Summary table
                # Pattern: "TOTAL PREMIUM PAYABLE (`) 15,261.00"
                total_match = re.search(r'TOTAL PREMIUM PAYABLE\s+\(`\)\s+([\d,]+\.?\d*)', text)
                if not total_match:
                    # Alternative: without backtick
                    total_match = re.search(r'TOTAL PREMIUM PAYABLE[:\s]+[₹`]?\s*([\d,]+\.?\d*)', text)
                if total_match:
                    data['Total Premium'] = total_match.group(1).replace(",", "")
                
                # Net Premium: 12,933.00
                net_match = re.search(r'TOTAL PACKAGE PREMIUM[:\s]*\([^)]+\)\s+([\d,]+\.?\d*)', text)
                if net_match:
                    data['Net Premium'] = net_match.group(1).replace(",", "")

            # ===== GO DIGIT =====
            elif "Go Digit" in text or "Godigit" in text or "Digit" in text:
                data['Company'] = "Godigit"
                
                # Policy No: D228296513
                policy_match = re.search(r'Policy No[:\.\s]+([A-Z]?\d+)', text)
                if policy_match:
                    data['Policy No'] = policy_match.group(1).strip()
                
                # Name: ASHA RAKSHE
                name_match = re.search(r'^Name\s+([A-Z\s\.]+?)(?:\s+Vehicle Registration|\s+Partner|\n)', text, re.MULTILINE)
                if name_match:
                    data['Customer Name'] = name_match.group(1).strip()
                
                # Registration: MH03BA9703
                reg_match = re.search(r'Vehicle Registration No[:\.\s]+([A-Z]{2}\d{2}[A-Z]{2}\d{4})', text)
                if reg_match:
                    data['Registration No'] = reg_match.group(1).strip()
                
                # FIXED: Make + Model - "BAJAJ AUTO RE 205"
                make_match = re.search(r'Make[:\s]+([A-Z\s]+?)(?:\s+RTO Location|\n)', text)
                model_match = re.search(r'Model/Vehicle Variant[:\s]+([A-Z\s0-9/]+?)(?:\s+Engine|\n)', text)
                vehicle_info = ""
                if make_match:
                    vehicle_info = make_match.group(1).strip()
                if model_match:
                    model = model_match.group(1).strip()
                    vehicle_info += " " + model if vehicle_info else model
                data['Vehicle Make / Usage Type'] = vehicle_info
                
                # Date: 04-Oct-2025
                date_match = re.search(r'From[:\s]+(\d{2}-[A-Za-z]{3}-\d{4})', text)
                if date_match:
                    data['Date'] = date_match.group(1)
                
                # FIXED: Total Premium - exact format "Total Premium (`)"
                total_match = re.search(r'Total Premium\s+\(`\)\s+([\d,]+\.?\d*)', text)
                if total_match:
                    data['Total Premium'] = total_match.group(1).replace(",", "")
                
                # FIXED: Net Premium - exact format "Net Premium [A+B}"
                net_match = re.search(r'Net Premium\s+\[A\+B\}\s+\(`\)\s+([\d,]+\.?\d*)', text)
                if net_match:
                    data['Net Premium'] = net_match.group(1).replace(",", "")

            else:
                data['Company'] = "Unknown"
                
    except Exception as e:
        print(f"Error extracting data from {pdf_path}: {e}")
        
    return data


def add_to_sheet(data):
    row = [
        data.get('Policy No', ''),
        data.get('Customer Name', ''),
        data.get('Registration No', ''),
        data.get('Vehicle Make / Usage Type', ''),
        data.get('Date', ''),
        data.get('Total Premium', ''),
        data.get('Net Premium', ''),
        data.get('Company', '')
    ]
    sheet.append_row(row)
    print(f"✅ Added to sheet: {data.get('Registration No', 'N/A')} - {data.get('Company', 'Unknown')}")


def show_popup(pdf_path):
    def upload():
        data = extract_policy_data(pdf_path)
        data['Company'] = company_var.get()
        add_to_sheet(data)
        root.destroy()

    def ignore():
        root.destroy()

    root = Tk()
    root.title("PDF Action Required")
    root.attributes('-topmost', True)

    Label(root, text=f"New PDF detected:\n{os.path.basename(pdf_path)}").pack(padx=10, pady=10)

    company_var = StringVar(root)
    company_var.set("Select Company")

    categories = ["ICICI", "Reliance", "Godigit"]
    OptionMenu(root, company_var, *categories).pack(pady=5)

    Button(root, text="Upload", command=upload, bg="green", fg="white").pack(side="left", padx=20, pady=10)
    Button(root, text="Ignore", command=ignore, bg="red", fg="white").pack(side="right", padx=20, pady=10)

    root.mainloop()


class PDFHandler(FileSystemEventHandler):
    def process(self, path):
        if path.endswith(".pdf"):
            print("Detected PDF:", path)
            notification.notify(
                title="New PDF Downloaded",
                message=os.path.basename(path),
                timeout=5
            )
            show_popup(path)

    def on_created(self, event):
        if not event.is_directory:
            self.process(event.src_path)

    def on_modified(self, event):
        if not event.is_directory:
            self.process(event.src_path)


observer = Observer()
observer.schedule(PDFHandler(), DOWNLOAD_FOLDER, recursive=True)
observer.start()

print(f"Monitoring {DOWNLOAD_FOLDER} for new PDFs...")

try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    observer.stop()
observer.join()