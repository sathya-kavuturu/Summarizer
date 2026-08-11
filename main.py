import os
import re
import sys
import argparse
import time
import base64
from pathlib import Path

import yt_dlp

# Selenium imports
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.print_page_options import PrintOptions

import markdown
from pypdf import PdfWriter

def sanitize_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "", name).strip()

def get_video_info(url):
    ydl_opts = {
        'extract_flat': True,
        'quiet': True,
        'no_warnings': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info_dict = ydl.extract_info(url, download=False)
        return info_dict

def markdown_to_pdf(driver, summary_md, video_title, output_path):
    # Extract only the content inside the markdown code block, ignoring YouTube cards at the end
    match = re.search(r"```[a-zA-Z]*\s*(.*?)\s*```", summary_md, re.DOTALL)
    if match:
        summary_md = match.group(1)
    else:
        # Fallback if no code block was generated
        if summary_md.startswith("```markdown"):
            summary_md = summary_md[11:]
        elif summary_md.startswith("```"):
            summary_md = summary_md[3:]
        if summary_md.endswith("```"):
            summary_md = summary_md[:-3]
            
    summary_md = summary_md.strip()
    if summary_md.lower().startswith("markdown"):
        summary_md = summary_md[8:].strip()
        
    # Remove any trailing YouTube cards that Gemini sometimes appends to the text
    lines = summary_md.split('\n')
    title_to_check = video_title.lstrip('#').strip().lower()
    
    cutoff_index = len(lines)
    for i in range(max(0, len(lines) - 10), len(lines)):
        line_lower = lines[i].lower()
        if " views" in line_lower and "·" in line_lower:
            cutoff_index = max(0, i - 1)
            break
        elif title_to_check and len(title_to_check) > 5 and title_to_check in line_lower:
            cutoff_index = i
            break
            
    if cutoff_index < len(lines):
        summary_md = '\n'.join(lines[:cutoff_index]).strip()
            
    html_content = markdown.markdown(summary_md, extensions=['extra', 'codehilite'])
    
    display_title = video_title.lstrip('#').strip()
    
    styled_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
        body {{ font-family: Helvetica, Arial, sans-serif; font-size: 14px; line-height: 1.6; color: #333333; margin: 40px; }}
        h1 {{ 
            color: #2A3F54; 
            font-size: 28px; 
            text-align: center; 
            margin-bottom: 10px; 
            border-bottom: 2px solid #3498DB; 
            padding-bottom: 15px; 
        }}
        .subtitle {{
            text-align: center;
            color: #7F8C8D;
            font-style: italic;
            font-size: 14px;
            margin-bottom: 40px;
        }}
        h2 {{ 
            color: #2980B9; 
            font-size: 20px; 
            margin-top: 40px; 
            margin-bottom: 20px; 
            border-left: 5px solid #3498DB;
            padding-left: 15px;
        }}
        h3 {{ color: #2C3E50; font-size: 16px; margin-top: 30px; margin-bottom: 15px; }}
        p {{ margin-bottom: 20px; margin-top: 0px; text-align: left; }}
        ul, ol {{ margin-bottom: 20px; margin-top: 10px; padding-left: 40px; }}
        li {{ margin-bottom: 10px; text-align: left; }}
        blockquote {{
            background-color: #E8F4F8;
            border-left: 5px solid #3498DB;
            padding: 20px;
            margin: 25px 0;
            color: #2C3E50;
            border-radius: 0px 8px 8px 0px;
        }}
        strong {{ color: #2C3E50; }}
        code {{ font-family: Courier, monospace; background-color: #f5f5f5; padding: 2px 4px; font-size: 12px; }}
        pre {{ background-color: #f5f5f5; padding: 15px; border-radius: 5px; font-family: Courier, monospace; font-size: 12px; }}
        @media print {{
            * {{
                -webkit-print-color-adjust: exact !important;
                print-color-adjust: exact !important;
            }}
        }}
    </style>
    </head>
    <body>
    <h1>{display_title}</h1>
    <div class="subtitle">Notes from YouTube Video</div>
    {html_content}
    </body>
    </html>
    """
    
    # Save to a temporary file
    temp_html = os.path.join(os.getcwd(), "temp_render.html")
    with open(temp_html, "w", encoding="utf-8") as f:
        f.write(styled_html)
        
    # Save original window handle
    original_window = driver.current_window_handle
    
    # Open it in the browser in a new tab natively
    file_url = f"file:///{temp_html.replace(chr(92), '/')}"
    driver.switch_to.new_window('tab')
    driver.get(file_url)
    
    # Give it a tiny bit to render completely
    time.sleep(1)
    
    # Print to PDF natively using Chrome
    print_options = PrintOptions()
    print_options.margin_top = 1.0
    print_options.margin_bottom = 1.0
    print_options.margin_left = 1.0
    print_options.margin_right = 1.0
    
    pdf_base64 = driver.print_page(print_options)
    
    with open(output_path, "wb") as f:
        f.write(base64.b64decode(pdf_base64))
        
    # Close tab and switch back to main tab
    driver.close()
    driver.switch_to.window(original_window)
    
    # Cleanup temp file
    if os.path.exists(temp_html):
        os.remove(temp_html)
        
    return True

def merge_pdfs(pdf_paths, output_path):
    merger = PdfWriter()
    for pdf_path in pdf_paths:
        merger.append(pdf_path)
    merger.write(output_path)
    merger.close()

def interact_with_gemini(driver, prompt):
    try:
        editor = None
        try:
            editor = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, 'div[contenteditable="true"]'))
            )
        except:
            editor = driver.find_element(By.CSS_SELECTOR, '[role="textbox"]')
            
        editor.click()
        
        escaped_prompt = prompt.replace('\\', '\\\\').replace('`', '\\`').replace('$', '\\$')
        driver.execute_script(f"""
            const el = arguments[0];
            el.textContent = `{escaped_prompt}`;
            el.dispatchEvent(new Event('input', {{ bubbles: true }}));
        """, editor)
        
        time.sleep(1) 
        editor.send_keys(" ") 
        time.sleep(1)
        
        # Count how many messages exist BEFORE we send the prompt
        initial_msg_count = len(driver.find_elements(By.CSS_SELECTOR, 'message-content'))
        
        try:
            send_btn = driver.find_element(By.CSS_SELECTOR, 'button[aria-label*="Send message"]')
            send_btn.click()
        except:
            try:
                send_btn = driver.find_element(By.CSS_SELECTOR, 'button[aria-label*="Submit"]')
                send_btn.click()
            except:
                editor.send_keys(Keys.ENTER)
                
        print("  -> Waiting for Gemini to generate response (this can take a minute)...")
        time.sleep(2)
        
        previous_len = -1
        stable_count = 0
        response_text = ""
        
        timeout = 600  # Give Gemini up to 10 minutes to generate massive summaries
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            time.sleep(3)
            elements = driver.find_elements(By.CSS_SELECTOR, 'message-content')
            
            # Wait until a NEW message bubble has actually appeared!
            if len(elements) <= initial_msg_count:
                continue
                
            latest_response = elements[-1].text
            current_len = len(latest_response)
            
            if current_len == previous_len and current_len > 0:
                stable_count += 1
            else:
                stable_count = 0
                
            previous_len = current_len
            response_text = latest_response
            
            if stable_count >= 3:
                break
        
        return response_text
    
    except Exception as e:
        print(f"  -> Error interacting with Gemini UI: {e}")
        return None

def process_url(url):
    print(f"Analyzing URL: {url}")
    info = get_video_info(url)
    
    is_playlist = 'entries' in info
    if is_playlist:
        title = info.get('title', 'Unknown Playlist')
        videos = list(info['entries'])
        print(f"Found playlist: {title} with {len(videos)} videos.")
    else:
        title = info.get('title', 'Unknown Video')
        videos = [info]
        print(f"Found single video: {title}")
        
    folder_name = sanitize_filename(title)
    output_dir = Path(folder_name)
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Outputs will be saved to folder: {output_dir.absolute()}")
    
    generated_pdfs = []
    
    print("\nLaunching browser...")
    user_data_dir = os.path.join(os.getcwd(), 'selenium_profile')
    
    chrome_options = Options()
    chrome_options.add_argument(f"user-data-dir={user_data_dir}")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
    driver.get('https://gemini.google.com/')
    
    print("\n" + "="*60)
    print("ACTION REQUIRED:")
    print("1. Please log in to your Google account if you haven't already.")
    print("2. Navigate to the SAME CHAT you want to use for the entire playlist (if desired).")
    print("3. Ensure you are looking at the chat interface where prompts can be typed.")
    print("4. Press ENTER in this console when you are ready to start summarizing.")
    print("="*60 + "\n")
    
    input("Press ENTER when ready...")
    
    for index, video in enumerate(videos, start=1):
        video_title = video.get('title', f"Video_{index}")
        video_id = video.get('id')
        
        if not video_id:
            print(f"Skipping video {index}: Could not determine video ID.")
            continue
            
        print(f"\nProcessing [{index}/{len(videos)}]: {video_title} (ID: {video_id})")
        
        video_url = f"https://www.youtube.com/watch?v={video_id}"
        prompt = (
            f"I have gone through the video but I want the notes to revise. Give me extremely detailed notes which cover all topics mentioned in the video: {video_url}\n\n"
            f"CRITICAL: You MUST output the entire summary inside a single ```markdown code block.\n"
            f"Do NOT include any YouTube video cards, links, video title, channel name, view count, or any other metadata outside or inside the code block.\n\n"
            f"Formatting rules for inside the code block:\n"
            f"- Do NOT add a main title (H1) at the top, nor any video metadata at the bottom.\n"
            f"- Do NOT start the content with the word 'markdown'.\n"
            f"- Do NOT include any 'Thinking Process', 'Format Constraints Check', or 'Drafts'. Output ONLY the final notes.\n"
            f"- Do NOT output large walls of text. You MUST break down all information into bite-sized bullet points.\n"
            f"- Use H2 (##) for main sections.\n"
            f"- Use Blockquotes (>) for key definitions, core concepts, or important callouts.\n"
            f"- Use bullet points (-) for ALL supporting details and lists.\n"
            f"- Use bold text for key terms.\n"
            f"- Ensure there is an empty blank line between EVERY single paragraph, list item, or blockquote.\n\n"
            f"Here is an EXACT example of the format you MUST follow inside the code block:\n\n"
            f"```markdown\n"
            f"## 1. Event-Oriented View vs. Systems View\n\n"
            f"> **Event-Oriented View:** Focusing on discrete events and reacting to them. It perceives the world as a series of disconnected incidents.\n\n"
            f"- Common in daily life (news, social media).\n"
            f"- Characterized by reactive problem-solving.\n"
            f"- **Drawback:** Solves immediate problems but often fails to address the root causes, leading to problems recurring or shifting elsewhere. Leverage point for lasting change is low.\n\n"
            f"> **Systems View:** Looking at patterns of behavior over time and understanding the underlying structures driving those patterns.\n\n"
            f"- Moves away from discrete events to see how components link and evolve.\n"
            f"- Aims to identify patterns of behavior (e.g., improving, declining, cyclic).\n"
            f"- Focuses on **System Structure**: The underlying architecture that drives behavior, which in turn causes events.\n"
            f"```"
        )
        
        print("  -> Sending prompt to Gemini...")
        summary_md = interact_with_gemini(driver, prompt)
        
        if not summary_md:
            print("  -> Skipping this video due to failure.")
            continue
            
        pdf_filename = f"{index:02d}_{sanitize_filename(video_title)}.pdf"
        pdf_path = output_dir / pdf_filename
        
        print(f"  -> Generating beautifully styled PDF: {pdf_filename}...")
        success = markdown_to_pdf(driver, summary_md, video_title, str(pdf_path))
        
        if success:
            print(f"  -> Successfully created {pdf_filename}")
            generated_pdfs.append(str(pdf_path))
        else:
            print(f"  -> Failed to generate PDF for {video_title}")
            
    driver.quit()
        
    if generated_pdfs:
        print("\nMerging all PDFs into Master Summary...")
        master_pdf_path = output_dir / "Master_Summary.pdf"
        merge_pdfs(generated_pdfs, str(master_pdf_path))
        print(f"Master PDF created successfully: {master_pdf_path.absolute()}")
    else:
        print("\nNo PDFs were generated. Master PDF creation skipped.")
        
    print("\nProcess completed!")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Summarize a YouTube video or playlist using Gemini via Browser and generate perfect PDFs.")
    parser.add_argument("url", help="YouTube video or playlist URL")
    
    args = parser.parse_args()
    process_url(args.url)
