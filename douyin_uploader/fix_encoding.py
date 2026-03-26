with open('main.py', 'rb') as f:
    content = f.read()

# Current (wrong): e68993e5a5bd = 打好
# Correct: e68a96e99fb3 = 抖音

old = b'\xe6\x89\x93\xe5\xa5\xbd'  # 打好
new = b'\xe6\x8a\x96\xe9\x9f\xb3'  # 抖音

count = content.count(old)
print(f'Found {count} occurrences of 打好 that should be 抖音')

if count > 0:
    content = content.replace(old, new)
    with open('main.py', 'wb') as f:
        f.write(content)
    print('Fixed and saved!')
else:
    print('No occurrences found - already fixed or different corruption')

# Verify
with open('main.py', 'rb') as f:
    verify = f.read()

lines = verify.split(b'\n')
for i, line in enumerate(lines):
    if b'app = FastAPI' in line or (b'title: str =' in line and i == 117):
        decoded = line.decode('utf-8', errors='replace')
        print(f'Line {i+1}: {decoded}')