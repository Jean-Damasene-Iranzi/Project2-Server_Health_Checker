#!/usr/bin/env python3
import os
import json
import time
import requests
import concurrent.futures
import smtplib  # Added for Feature 13: Email communication protocol
from email.mime.text import MIMEText  # Simplifies forming standard mail headers

def load_servers():
    env_servers = os.environ.get("SERVERS")
    if env_servers:
        print("[Config] Loading servers from environment variable...")
        return [url.strip() for url in env_servers.split(",") if url.strip()]

    config_filename = "config.json"
    if os.path.exists(config_filename):
        print(f"[Config] Loading servers from '{config_filename}'...\n")
        with open(config_filename, "r", encoding="utf-8") as file:
            data = json.load(file)
            return data.get("servers", [])

    raise FileNotFoundError("Configuration Error: No server endpoints provided.")


def check_server(url):
    result = {
        "url": url,
        "status": "DOWN",
        "status_code": None,
        "response_time_ms": 0,
        "is_slow": False
    }

    max_attempts = 3
    for attempt in range(1, max_attempts + 1):
        try:
            start_time = time.perf_counter()
            response = requests.get(url, timeout=3)
            end_time = time.perf_counter()
            
            result["response_time_ms"] = int((end_time - start_time) * 1000)
            result["status_code"] = response.status_code

            if result["response_time_ms"] > 500:
                result["is_slow"] = True

            if 200 <= response.status_code <= 299:
                result["status"] = "OK"
                try:
                    json_body = response.json()
                    if json_body.get("status") == "ok" or "slideshow" in json_body:
                        result["status"] = "OK"
                except requests.exceptions.JSONDecodeError:
                    pass
                break
            else:
                result["status"] = "DOWN"

        except requests.exceptions.Timeout:
            result["status"] = "TIMEOUT"
        except requests.exceptions.RequestException:
            result["status"] = "DOWN"

        if attempt < max_attempts:
            time.sleep(0.5)

    return result


def format_result(result):
    display_url = result["url"].replace("https://", "").replace("http://", "")
    status = result["status"]
    code = f"({result['status_code']})" if result["status_code"] else ""
    time_taken = f"— {result['response_time_ms']}ms" if result["response_time_ms"] > 0 else ""
    slow_flag = " [slow]" if result["is_slow"] else ""

    if status == "TIMEOUT":
        return f"{display_url:<25} — TIMEOUT"
    elif status == "DOWN" and not result["status_code"]:
        return f"{display_url:<25} — DOWN"
        
    return f"{display_url:<25} — {status} {code:<6} {time_taken}{slow_flag}"


def send_email_alert(failed_list):
    """
    Feature 13: Configures and dispatches an alert email when outages occur.
    """
    print("\n[!] Outages detected! Preparing incident email notification...")
    
    # 1. Define Message Metadata
    sender_email = "monitor@yourcompany.com"
    receiver_email = "admin@yourcompany.com"
    
    # 2. Build the body layout
    body_content = (
        "CRITICAL INFRASTRUCTURE ALERT\n"
        "========================================\n"
        "The automated Server Health Checker script detected down or non-responsive services.\n\n"
        f"Failed Services:\n - " + "\n - ".join(failed_list) + "\n\n"
        "Please review backend service states immediately."
    )
    
    # 3. Encapsulate content using standard email formatting objects
    msg = MIMEText(body_content)
    msg["Subject"] = f"⚠️ CRITICAL OUTAGE ALERT: {len(failed_list)} Services Down"
    msg["From"] = sender_email
    msg["To"] = receiver_email

    # 4. Connect to server and dispatch
    try:
        # Note: We connect to localhost (port 1025) for local safe debugging environment setup.
        # In a real environment, this would point to something like 'smtp.gmail.com', port 587.
        with smtplib.SMTP("localhost", 1025) as server:
            server.sendmail(sender_email, [receiver_email], msg.as_string())
        print("[✓] Outage notification alert email sent successfully!")
    except Exception as e:
        print(f"[X] Could not dispatch alert email: {e}")
        print("    (Tip: Make sure your local debug mail server is running or configure production SMTP credentials).")


def check_all_servers():
    servers = load_servers()
    failed_services = []
    
    print("--- Server Status Report (Parallel Check with Retries) ---")
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        results = executor.map(check_server, servers)
        
        for report in results:
            print(format_result(report))
            
            if report["status"] in ["DOWN", "TIMEOUT"]:
                clean_domain = report["url"].replace("https://", "").replace("http://", "")
                failed_services.append(clean_domain)
            
    print("\n========================================")
    if failed_services:
        print(f"Failed services: {', '.join(failed_services)}")
        print("========================================")
        # Feature 13: Trigger alert dispatch because the list is not empty
        send_email_alert(failed_services)
    else:
        print("Failed services: None (All Systems Operational!)")
        print("========================================")


def main():
    try:
        start = time.perf_counter()
        check_all_servers()
        end = time.perf_counter()
        print(f"Total script execution time: {end - start:.2f} seconds")
    except Exception as e:
        print(f"Execution Failed: {e}")

if __name__ == "__main__":
    main()