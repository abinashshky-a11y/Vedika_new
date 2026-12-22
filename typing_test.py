"""
Typing test (run in PowerShell):   python typing_test.py

1. Open Notepad and click inside it.
2. Run this script, then quickly click back inside Notepad.
3. After 6 seconds it types:  hello from Vedika 123
Paste everything it prints here.
"""
import time
import vedika_actions as v

print("You have 6 seconds. Click inside Notepad now...")
for n in range(6, 0, -1):
    print(n, flush=True)
    time.sleep(1)

title, ok, tried = v._type_text("hello from Vedika 123")
print("Window that had the keyboard:", repr(title))
print("Key events accepted by Windows:", ok, "of", tried)
if ok == 0:
    print("Windows refused the typing.")
elif "notepad" not in title.lower():
    print("Typing was sent, but the active window was not Notepad.")
else:
    print("Typing was sent to Notepad. Do you see the text?")
