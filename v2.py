from dotenv import load_dotenv
from typing import List
from pydantic import BaseModel

from browser_use.llm import ChatGoogle
from browser_use import Agent, BrowserSession, Controller

import asyncio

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
    # Path to Chromium-based executable (optional)
    executable_path='/usr/bin/google-chrome',
    # For Windows:
    # executable_path='C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',

    # Use a specific data directory (set to None for incognito mode)
    user_data_dir='~/.config/browseruse/profiles/default',  # default location

    # headless=False,  # Uncomment for visible browser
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
    initial_actions = [
        {"go_to_url": {"url": "https://www.google.com", "new_tab": True}},
        # {"go_to_url": {"url": "https://en.wikipedia.org/wiki/Randomness", "new_tab": True}},
        # {"scroll_down": {"amount": 1000}},
    ]

    sensitive_data = {
        "https://*.example.com": {
            "x_member_number": "123235325",
            "x_passphrase": "abcwe234",
        }
    }

    agent = Agent(
        task="Go to Hacker News 'Show HN' and give me the first 5 posts",
        llm=llm,
        browser_session=browser_session,
        controller=controller,
        initial_actions=initial_actions,
        sensitive_data=sensitive_data,
    )

    result = await agent.run()
    print(result.final_result())

    data = result.final_result()
    parsed: Posts = Posts.model_validate_json(data)

    await browser_session.kill()


if __name__ == "__main__":
    asyncio.run(main())
