import time
from huggingface_hub import HfApi
for i in range(6):
    try:
        r=HfApi().upload_folder(folder_path="journals",path_in_repo="entry/journals_ocr",repo_id="captgouda24/newspaper-ads-data",repo_type="dataset",commit_message="entry/journals_ocr: GDJ 1898-1922 + AEGT 1882-1922 IA OCR (complete, 1052 issues)",allow_patterns=["*.gz","*_djvu.txt"])
        print("OK",r,flush=True);break
    except Exception as e:
        print("ERR",repr(e)[:300],flush=True);time.sleep(900)
