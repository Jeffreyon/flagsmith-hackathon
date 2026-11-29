import subprocess, os, shutil, zipfile, ssl, urllib.request, urllib.error

# Download ngrok for Windows (64-bit)
url = 'https://bin.equinoxio.com/a/d/r13z3bcbec0f/ngrok-stable-windows-amd64.zip'
zip_path = r'C:\Users\ELITEBOOK\Downloads\ngrok.zip'

# Remove existing if present
if os.path.exists(zip_path):
    os.remove(zip_path)

# Download using Python urllib with SSL bypass
try:
    req = urllib.request.Request(url)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, context=ctx) as response:
        with open(zip_path, 'wb') as f:
            f.write(response.read())
    print('Download successful')
except Exception as e:
    print(f'Download error: {e}')
    import traceback
    traceback.print_exc()

# Check file size
if os.path.exists(zip_path):
    size = os.path.getsize(zip_path)
    print(f'Zip file size: {size} bytes')
    if size > 1000000:  # ngrok windows zip should be > 1MB
        print('Zip looks valid')
        
        # Extract to ngrok folder
        ngrok_dir = r'C:\Users\ELITEBOOK\ngrok'
        os.makedirs(ngrok_dir, exist_ok=True)
        
        # Extract using Python's zipfile
        try:
            with zipfile.ZipFile(zip_path, 'r') as zf:
                zf.extractall(ngrok_dir)
            print('Extract successful')
        except Exception as e:
            print(f'Extract error: {e}')
            import traceback
            traceback.print_exc()
        
        # Check if ngrok.exe exists
        ngrok_exe = os.path.join(ngrok_dir, 'ngrok.exe')
        if os.path.exists(ngrok_exe):
            print(f'ngrok.exe installed at: {ngrok_exe}')
            print('ngrok is ready for Windows!')
            # List some files
            files = os.listdir(ngrok_dir)
            print(f'Files in ngrok dir: {files[:10]}')
        else:
            print('ngrok.exe not found at expected location')
            print('Files in ngrok dir:', os.listdir(ngrok_dir)[:10])
    else:
        print('Zip too small, download may have failed')
        print('File size:', size)
else:
    print('Zip file not found')