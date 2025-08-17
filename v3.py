from dotenv import load_dotenv
from typing import List
from pydantic import BaseModel

from browser_use.llm import ChatGoogle
from browser_use import Agent, BrowserSession, Controller

import asyncio
import os

# Load environment variables
load_dotenv()


# -------------------------
# Data Models
# -------------------------
class Post(BaseModel):
    caption: str
    url: str


class Posts(BaseModel):
    posts: List[Post]


# -------------------------
# Controller Setup
# -------------------------
controller = Controller(output_model=Posts)

# -------------------------
# Browser Session Setup
# -------------------------
browser_session = BrowserSession(
    # Remove the executable_path to let browser-use handle it automatically
    # executable_path='/usr/bin/google-chrome',  # Comment this out
    
    # Use None for temporary profile to avoid lock issues
    user_data_dir=None,  # This will use incognito/temporary mode
    
    # Set headless to True to avoid GUI module issues
    headless=True,
    
    # Add chrome arguments to fix common Linux issues
    browser_args=[
        '--no-sandbox',
        '--disable-dev-shm-usage',
        '--disable-gpu',
        '--disable-software-rasterizer',
        '--disable-background-timer-throttling',
        '--disable-backgrounding-occluded-windows',
        '--disable-renderer-backgrounding',
        '--disable-features=TranslateUI',
        '--disable-extensions-except=uBlock Origin,I still don\'t care about cookies,ClearURLs',
        '--disable-default-apps',
        '--no-first-run',
        '--disable-web-security',
        '--disable-features=VizDisplayCompositor'
    ],
    
    # Restrict domains for security (addresses the sensitive_data warning)
    allowed_domains=['news.ycombinator.com', 'google.com']
)


# -------------------------
# LLM Setup
# -------------------------
llm = ChatGoogle(
    model='gemini-2.0-flash-exp',
    # temperature=0.0,
    # timeout=100,  # for complex tasks
)


# -------------------------
# Main Script
# -------------------------
async def main():
    # Simplified initial actions - remove Google.com as it's not needed
    initial_actions = [
        {"go_to_url": {"url": "https://news.ycombinator.com/show", "new_tab": False}},
    ]

    # Remove sensitive_data since we're restricting domains
    # This addresses the security warning in your logs
    # sensitive_data = {
    #     "https://*.example.com": {
    #         "x_member_number": "123235325",
    #         "x_passphrase": "abcwe234",
    #     }
    # }

    try:
        agent = Agent(
            task="Go to Hacker News 'Show HN' and give me the first 5 posts with their titles and URLs",
            llm=llm,
            browser_session=browser_session,
            controller=controller,
            initial_actions=initial_actions,
            # sensitive_data=sensitive_data,  # Commented out
        )

        print("Starting browser automation...")
        result = await agent.run()
        
        print("\n=== Raw Result ===")
        print(result.final_result())
        
        # Try to parse the result
        try:
            data = result.final_result()
            if data:
                parsed: Posts = Posts.model_validate_json(data)
                print("\n=== Parsed Posts ===")
                for i, post in enumerate(parsed.posts, 1):
                    print(f"{i}. {post.caption}")
                    print(f"   URL: {post.url}\n")
            else:
                print("No data returned from agent")
        except Exception as parse_error:
            print(f"Failed to parse result: {parse_error}")
            print("Raw data:", data if 'data' in locals() else "No data")
            
    except Exception as e:
        print(f"Agent execution failed: {e}")
        
    finally:
        # Always try to clean up
        try:
            await browser_session.kill()
            print("Browser session closed successfully")
        except Exception as cleanup_error:
            print(f"Error during cleanup: {cleanup_error}")


if __name__ == "__main__":
    # Check system resources before starting
    try:
        import psutil
        cpu_percent = psutil.cpu_percent(interval=1)
        memory_percent = psutil.virtual_memory().percent
        print(f"System Status - CPU: {cpu_percent}%, Memory: {memory_percent}%")
        
        if cpu_percent > 90:
            print("⚠️  Warning: High CPU usage detected. Consider closing other applications.")
            
    except ImportError:
        print("Install psutil for system monitoring: pip install psutil")
    
    asyncio.run(main())