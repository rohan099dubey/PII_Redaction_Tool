import requests

url = "http://localhost:8000/api/redact"
files = {'file': open('../Red Herring Prospectus.docx', 'rb')}
data = {'mode': 'blackout'}

print("Testing API (Blackout mode)...")
response = requests.post(url, files=files, data=data)
if response.status_code == 200:
    print("Success!")
    print(response.json())
else:
    print(f"Error: {response.status_code}")
    print(response.text)
