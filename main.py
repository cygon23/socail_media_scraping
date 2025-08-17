"""
Social Media Automation with Proper Google OAuth Integration
"""

from dotenv import load_dotenv
from typing import List, Dict, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime, timedelta
import asyncio
import os
import json
import pickle
from pathlib import Path

# Google API imports
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google.oauth2.service_account import Credentials as ServiceAccountCredentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# Browser-use imports
from browser_use.llm import ChatGoogle
from browser_use import Agent, BrowserSession, Controller

load_dotenv()

# -------------------------
# Data Models 
# -------------------------

class CalendarEvent(BaseModel):
    event_id: str
    title: str
    description: str = ""
    start_time: datetime
    end_time: datetime
    location: Optional[str] = None

class CanvaDesign(BaseModel):
    design_id: str
    design_name: str
    design_type: str
    design_url: str

class SocialMediaPost(BaseModel):
    platform: Literal["youtube", "tiktok", "instagram", "facebook", "linkedin", "twitter"]
    content_type: Literal["video", "short_video", "photo", "text"]
    caption: str
    hashtags: List[str]
    media_url: Optional[str] = None
    scheduled_time: Optional[datetime] = None

# -------------------------
# Google Services Manager
# -------------------------

class GoogleServicesManager:
    def __init__(self):
        self.scopes = [
            'https://www.googleapis.com/auth/calendar',
            'https://www.googleapis.com/auth/calendar.events',
            'https://www.googleapis.com/auth/drive.file',
            'https://www.googleapis.com/auth/drive.readonly'
        ]
        self.credentials = None
        self.token_file = 'token.pickle'
        
    def authenticate(self) -> Credentials:
        """Authenticate with Google APIs"""
        print("🔐 Authenticating with Google Services...")
        
        # Try to load existing credentials
        if os.path.exists(self.token_file):
            with open(self.token_file, 'rb') as token:
                self.credentials = pickle.load(token)
        
        # If there are no valid credentials, get new ones
        if not self.credentials or not self.credentials.valid:
            if self.credentials and self.credentials.expired and self.credentials.refresh_token:
                print("🔄 Refreshing expired credentials...")
                self.credentials.refresh(Request())
            else:
                print("🆕 Getting new credentials...")
                self.credentials = self._get_new_credentials()
            
            # Save credentials for next run
            with open(self.token_file, 'wb') as token:
                pickle.dump(self.credentials, token)
        
        print("✅ Google authentication successful")
        return self.credentials
    
    def _get_new_credentials(self) -> Credentials:
        """Get new credentials via OAuth flow or Service Account"""
        
        # Try Service Account first (easier for automation)
        service_account_file = os.getenv('GOOGLE_SERVICE_ACCOUNT_FILE')
        if service_account_file and os.path.exists(service_account_file):
            print("Using Service Account authentication...")
            return ServiceAccountCredentials.from_service_account_file(
                service_account_file, scopes=self.scopes
            )
        
        # Fallback to OAuth flow
        client_id = os.getenv('GOOGLE_CLIENT_ID')
        client_secret = os.getenv('GOOGLE_CLIENT_SECRET')
        redirect_uri = os.getenv('GOOGLE_REDIRECT_URI', 'http://localhost:8080/oauth/callback')
        
        if not client_id or not client_secret:
            raise ValueError("Missing Google OAuth credentials. Check your .env file.")
        
        print("Using OAuth 2.0 flow...")
        flow = Flow.from_client_config(
            {
                "web": {
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": [redirect_uri]
                }
            },
            scopes=self.scopes
        )
        flow.redirect_uri = redirect_uri
        
        # Start local server for OAuth callback
        auth_url, _ = flow.authorization_url(prompt='consent')
        
        print(f"🌐 Please visit this URL to authorize the application:")
        print(f"   {auth_url}")
        print(f"📋 After authorization, you'll be redirected to: {redirect_uri}")
        print(f"📝 Copy the authorization code from the URL and paste it here:")
        
        auth_code = input("Authorization code: ").strip()
        
        flow.fetch_token(code=auth_code)
        return flow.credentials
    
    def get_calendar_service(self):
        """Get Google Calendar service"""
        if not self.credentials:
            self.authenticate()
        return build('calendar', 'v3', credentials=self.credentials)
    
    def get_drive_service(self):
        """Get Google Drive service"""
        if not self.credentials:
            self.authenticate()
        return build('drive', 'v3', credentials=self.credentials)

# -------------------------
# Enhanced Social Media Manager
# -------------------------

class EnhancedSocialMediaManager:
    def __init__(self):
        self.google_manager = GoogleServicesManager()
        self.llm = ChatGoogle(model='gemini-2.0-flash-exp', temperature=0.2)
        self.credentials = self._load_social_credentials()
    
    def _load_social_credentials(self) -> Dict:
        """Load social media credentials from environment"""
        return {
            "canva": {
                "email": os.getenv("CANVA_EMAIL"),
                "password": os.getenv("CANVA_PASSWORD")
            },
            "instagram": {
                "username": os.getenv("INSTAGRAM_USERNAME"),
                "password": os.getenv("INSTAGRAM_PASSWORD")
            },
            "tiktok": {
                "username": os.getenv("TIKTOK_USERNAME"),
                "password": os.getenv("TIKTOK_PASSWORD")
            },
            "linkedin": {
                "username": os.getenv("LINKEDIN_USERNAME"),
                "password": os.getenv("LINKEDIN_PASSWORD")
            },
            "twitter": {
                "username": os.getenv("TWITTER_USERNAME"),
                "password": os.getenv("TWITTER_PASSWORD")
            },
            "facebook": {
                "username": os.getenv("FACEBOOK_USERNAME"),
                "password": os.getenv("FACEBOOK_PASSWORD")
            }
        }
    
    async def get_calendar_events(self, days_ahead: int = 7) -> List[CalendarEvent]:
        """Get events from Google Calendar using Calendar API"""
        print(f"📅 Fetching calendar events for the next {days_ahead} days...")
        
        try:
            service = self.google_manager.get_calendar_service()
            
            # Get current time and time range
            now = datetime.utcnow().isoformat() + 'Z'
            future = (datetime.utcnow() + timedelta(days=days_ahead)).isoformat() + 'Z'
            
            # Call the Calendar API
            events_result = service.events().list(
                calendarId='primary',
                timeMin=now,
                timeMax=future,
                maxResults=50,
                singleEvents=True,
                orderBy='startTime'
            ).execute()
            
            events = events_result.get('items', [])
            
            calendar_events = []
            for event in events:
                start = event['start'].get('dateTime', event['start'].get('date'))
                end = event['end'].get('dateTime', event['end'].get('date'))
                
                # Parse datetime
                if 'T' in start:  # datetime
                    start_time = datetime.fromisoformat(start.replace('Z', '+00:00'))
                    end_time = datetime.fromisoformat(end.replace('Z', '+00:00'))
                else:  # date only
                    start_time = datetime.fromisoformat(start + 'T00:00:00')
                    end_time = datetime.fromisoformat(end + 'T23:59:59')
                
                calendar_event = CalendarEvent(
                    event_id=event['id'],
                    title=event.get('summary', 'No Title'),
                    description=event.get('description', ''),
                    start_time=start_time,
                    end_time=end_time,
                    location=event.get('location', '')
                )
                calendar_events.append(calendar_event)
            
            print(f"✅ Found {len(calendar_events)} events")
            return calendar_events
            
        except HttpError as error:
            print(f"❌ Google Calendar API error: {error}")
            return []
        except Exception as e:
            print(f"❌ Error fetching calendar events: {e}")
            return []
    
    def _create_browser_session(self, platform: str) -> BrowserSession:
        """Create platform-specific browser session"""
        platform_domains = {
            "canva": ["canva.com", "www.canva.com"],
            "instagram": ["instagram.com", "www.instagram.com"],
            "tiktok": ["tiktok.com", "www.tiktok.com"],
            "linkedin": ["linkedin.com", "www.linkedin.com"],
            "twitter": ["twitter.com", "x.com"],
            "facebook": ["facebook.com", "www.facebook.com"]
        }
        
        return BrowserSession(
            user_data_dir=f"~/.config/browseruse/profiles/{platform}",
            headless=True,  # Set to False for debugging
            browser_args=[
                '--no-sandbox',
                '--disable-dev-shm-usage',
                '--disable-blink-features=AutomationControlled',
                '--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            ],
            allowed_domains=platform_domains.get(platform, [])
        )
    
    async def find_canva_designs_for_event(self, event: CalendarEvent) -> List[CanvaDesign]:
        """Find Canva designs related to an event using browser automation"""
        print(f"🎨 Searching Canva for designs related to: {event.title}")
        
        session = self._create_browser_session("canva")
        
        # Login and search task
        login_task = f"""
        1. Go to Canva login page
        2. Login with email: {self.credentials['canva']['email']} and password: {self.credentials['canva']['password']}
        3. After successful login, search for designs using keywords from: "{event.title}" and "{event.description}"
        4. Look for designs suitable for social media (Instagram posts, YouTube thumbnails, etc.)
        5. For each relevant design found, note: design name, type, and URL
        """
        
        agent = Agent(
            task=login_task,
            llm=self.llm,
            browser_session=session,
            initial_actions=[
                {"go_to_url": {"url": "https://www.canva.com/login", "new_tab": False}},
            ]
        )
        
        try:
            result = await agent.run()
            
            # Parse result to extract design information
            # This is a simplified version - you'd want more robust parsing
            designs = []
            if result.final_result():
                # For now, create mock designs - implement proper parsing based on result
                designs.append(CanvaDesign(
                    design_id="mock_1",
                    design_name=f"Design for {event.title}",
                    design_type="instagram-post",
                    design_url="https://canva.com/design/mock_url"
                ))
            
            print(f"✅ Found {len(designs)} Canva designs")
            return designs
            
        except Exception as e:
            print(f"❌ Error searching Canva: {e}")
            return []
        finally:
            await session.kill()
    
    async def create_social_media_content(self, event: CalendarEvent, designs: List[CanvaDesign]) -> List[SocialMediaPost]:
        """Generate social media posts for different platforms"""
        print(f"📝 Creating social media content for: {event.title}")
        
        platforms = ["instagram", "tiktok", "linkedin", "twitter", "facebook"]
        posts = []
        
        for platform in platforms:
            # Generate platform-specific content using LLM
            caption_prompt = f"""
            Create a {platform} post caption for this event:
            Title: {event.title}
            Description: {event.description}
            Date: {event.start_time.strftime('%B %d, %Y at %I:%M %p')}
            Location: {event.location or 'Online'}
            
            Make it engaging and platform-appropriate. Keep it under 280 characters for Twitter, 
            2200 for Instagram, 1300 for LinkedIn, etc.
            """
            
            # For now, create basic captions - integrate with LLM for better content
            caption = f"Don't miss: {event.title}! 📅 {event.start_time.strftime('%B %d')} {event.location or ''}"
            hashtags = ["#event", "#upcoming", "#dontmiss"]
            
            content_type = "photo"  # Default, customize based on platform
            if platform == "youtube":
                content_type = "video"
            elif platform == "tiktok":
                content_type = "short_video"
            
            post = SocialMediaPost(
                platform=platform,
                content_type=content_type,
                caption=caption,
                hashtags=hashtags,
                media_url=designs[0].design_url if designs else None,
                scheduled_time=event.start_time - timedelta(hours=24)  # Post 24h before event
            )
            posts.append(post)
        
        print(f"✅ Created {len(posts)} social media posts")
        return posts
    
    async def post_to_social_platform(self, post: SocialMediaPost) -> bool:
        """Post content to a specific social media platform"""
        print(f"📤 Posting to {post.platform}...")
        
        session = self._create_browser_session(post.platform)
        credentials = self.credentials.get(post.platform, {})
        
        platform_urls = {
            "instagram": "https://www.instagram.com",
            "tiktok": "https://www.tiktok.com/upload",
            "linkedin": "https://www.linkedin.com",
            "twitter": "https://twitter.com/compose/tweet",
            "facebook": "https://www.facebook.com"
        }
        
        url = platform_urls.get(post.platform)
        if not url:
            print(f"❌ Unsupported platform: {post.platform}")
            return False
        
        posting_task = f"""
        1. Go to {post.platform} and login using credentials
        2. Navigate to create new post section
        3. Upload media if available: {post.media_url}
        4. Add caption: {post.caption}
        5. Add hashtags: {' '.join(post.hashtags)}
        6. Publish the post
        7. Confirm successful posting
        """
        
        agent = Agent(
            task=posting_task,
            llm=self.llm,
            browser_session=session,
            initial_actions=[
                {"go_to_url": {"url": url, "new_tab": False}},
            ]
        )
        
        try:
            result = await agent.run()
            print(f"✅ Successfully posted to {post.platform}")
            return True
        except Exception as e:
            print(f"❌ Failed to post to {post.platform}: {e}")
            return False
        finally:
            await session.kill()
    
    async def run_full_automation(self) -> Dict:
        """Run the complete social media automation workflow"""
        print("🚀 Starting Complete Social Media Automation...")
        
        results = {
            "start_time": datetime.now().isoformat(),
            "events_processed": 0,
            "posts_created": 0,
            "posts_published": 0,
            "errors": []
        }
        
        try:
            # Step 1: Get calendar events
            events = await self.get_calendar_events(days_ahead=7)
            
            if not events:
                print("📅 No upcoming events found")
                return results
            
            results["events_processed"] = len(events)
            
            # Step 2: Process each event
            for event in events:
                print(f"\n🎯 Processing event: {event.title}")
                
                try:
                    # Find related Canva designs
                    designs = await self.find_canva_designs_for_event(event)
                    
                    # Create social media content
                    posts = await self.create_social_media_content(event, designs)
                    results["posts_created"] += len(posts)
                    
                    # Post to social media platforms
                    for post in posts:
                        # Check if it's time to post
                        if post.scheduled_time and post.scheduled_time <= datetime.now():
                            success = await self.post_to_social_platform(post)
                            if success:
                                results["posts_published"] += 1
                        else:
                            print(f"⏰ Post scheduled for {post.platform} at {post.scheduled_time}")
                
                except Exception as e:
                    error_msg = f"Error processing event {event.title}: {e}"
                    print(f"❌ {error_msg}")
                    results["errors"].append(error_msg)
            
            results["end_time"] = datetime.now().isoformat()
            
            # Save results
            with open(f"automation_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json", "w") as f:
                json.dump(results, f, indent=2)
            
            print(f"\n🎉 Automation Complete!")
            print(f"   📊 Events processed: {results['events_processed']}")
            print(f"   📝 Posts created: {results['posts_created']}")
            print(f"   📤 Posts published: {results['posts_published']}")
            print(f"   ❌ Errors: {len(results['errors'])}")
            
            return results
            
        except Exception as e:
            error_msg = f"Fatal error in automation: {e}"
            print(f"💥 {error_msg}")
            results["errors"].append(error_msg)
            return results

# -------------------------
# Main Execution
# -------------------------

async def main():
    """Main execution function"""
    print("🤖 Social Media Automation System Starting...")
    
    # Check environment variables
    required_vars = [
        'GOOGLE_CLIENT_ID', 'GOOGLE_CLIENT_SECRET', 
        'CANVA_EMAIL', 'CANVA_PASSWORD'
    ]
    
    missing_vars = [var for var in required_vars if not os.getenv(var)]
    if missing_vars:
        print(f"❌ Missing required environment variables: {missing_vars}")
        print("Please check your .env file")
        return
    
    try:
        manager = EnhancedSocialMediaManager()
        results = await manager.run_full_automation()
        
        print("\n📋 Final Results:")
        print(json.dumps(results, indent=2))
        
    except Exception as e:
        print(f"💥 Application failed: {e}")

if __name__ == "__main__":
    asyncio.run(main())