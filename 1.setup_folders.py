import os

base = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"

folders = [
    "1_guidelines",
    "2_extraction\\screenshots",
    "2_extraction\\json_data",
    "3_agent",
    "4_reports\\screenshots_flagged",
    "logs",
]

for folder in folders:
    path = os.path.join(base, folder)
    os.makedirs(path, exist_ok=True)
    print(f"Created: {path}")

print("\nAll folders created successfully!")