"""
Extract YouTube cookies from your browser and print them in Netscape format.
Run this script locally: python extract_yt_cookies.py

Then copy the output and paste it as the YOUTUBE_COOKIES environment variable
in your Vercel project settings:
  https://vercel.com/gauravmatariyas-projects/viralo-personal-studio/settings/environment-variables
"""
import sys

try:
    import browser_cookie3
except ImportError:
    print("Installing browser_cookie3 ...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "browser_cookie3"])
    import browser_cookie3

YOUTUBE_DOMAINS = (".youtube.com", "youtube.com")

def get_cookies():
    loaders = [
        ("Chrome",  browser_cookie3.chrome),
        ("Edge",    browser_cookie3.edge),
        ("Firefox", browser_cookie3.firefox),
    ]
    for name, loader in loaders:
        try:
            jar = loader(domain_name=".youtube.com")
            cookies = list(jar)
            if cookies:
                print(f"# Found {len(cookies)} YouTube cookies from {name}", file=sys.stderr)
                return cookies
        except Exception as e:
            print(f"# {name}: {e}", file=sys.stderr)
    return []

def to_netscape(cookies):
    lines = ["# Netscape HTTP Cookie File"]
    for c in cookies:
        domain = c.domain if c.domain.startswith(".") else "." + c.domain
        flag = "TRUE" if c.domain.startswith(".") else "FALSE"
        secure = "TRUE" if c.secure else "FALSE"
        expires = int(c.expires) if c.expires else 0
        lines.append(f"{domain}\t{flag}\t{c.path}\t{secure}\t{expires}\t{c.name}\t{c.value}")
    return "\n".join(lines)

if __name__ == "__main__":
    cookies = get_cookies()
    if not cookies:
        print("ERROR: No YouTube cookies found. Make sure you are logged in to YouTube in Chrome/Edge/Firefox.", file=sys.stderr)
        sys.exit(1)
    output = to_netscape(cookies)
    # Print to stdout — copy this entire output
    print(output)
    print("\n\n--- COPY EVERYTHING ABOVE THIS LINE ---", file=sys.stderr)
    print("Paste as YOUTUBE_COOKIES env var in Vercel.", file=sys.stderr)
