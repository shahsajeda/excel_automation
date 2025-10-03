import gspread

# Connect to Google Sheets using Service Account
gc = gspread.service_account(filename='credentials.json')

# Open your sheet by name
sheet = gc.open("PolicyData").sheet1

# Add a test row
test_row = ["12345", "Test Customer", "MH12AB1234", "Car", "2025-10-02", "5000", "4500", "ICICI"]
sheet.append_row(test_row)

print("Test row added successfully!")
