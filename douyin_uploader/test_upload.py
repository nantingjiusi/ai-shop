import requests
with open('test.xlsx', 'rb') as f:
    files = {'file': f}
    resp = requests.post('http://localhost:8081/api/excel/upload', files=files)
    print(f'Status: {resp.status_code}')
    data = resp.json()
    print(f'headers: {data.get("headers")}')
    print(f'preview: {data.get("preview")}')
    print(f'total_rows: {data.get("total_rows")}')
