import os.path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Scopes mapped strictly for Calendar Event manipulation
SCOPES = ["https://www.googleapis.com/auth/calendar.events"]

def book_meeting(title: str, start_iso: str, end_iso: str, guest_email: str) -> str:
    """
    Schedules a meeting on the user's Google Calendar.
    Args:
        title: Title of the meeting.
        start_iso: ISO 8601 formatted start datetime (e.g., '2026-04-12T10:00:00+05:30').
        end_iso: ISO 8601 formatted end datetime (e.g., '2026-04-12T11:00:00+05:30').
        guest_email: The email address of the person to invite.
    Returns:
        A strictly successful confirmation string or error detail.
    """
    creds = None
    
    # Securely load previously saved token.json
    if os.path.exists("token.json"):
        try:
            creds = Credentials.from_authorized_user_file("token.json", SCOPES)
        except Exception:
            pass

    # If there are no (valid) active credentials available, execute the OAuth login flow natively
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists("credentials.json"):
                # Notice how we return this to the LLM directly so it verbally tells you what's wrong!
                return "FUNCTION ERROR: 'credentials.json' is missing! Prompt the user to strictly download their OAuth 2.0 Client ID JSON from the Google Cloud Console and save it as 'credentials.json' in this folder."
            try:
                flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
                creds = flow.run_local_server(port=0)
            except Exception as e:
                return f"FUNCTION ERROR: Authenticator bridge failed: {e}"
                
        with open("token.json", "w") as token:
            token.write(creds.to_json())

    # Build and execute the API call
    try:
        service = build("calendar", "v3", credentials=creds)
        
        event = {
            'summary': title,
            'start': {'dateTime': start_iso},
            'end': {'dateTime': end_iso},
            'attendees': [{'email': guest_email}] if guest_email else []
        }

        # Insert the block into the remote primary Google Calendar
        event_result = service.events().insert(calendarId='primary', body=event).execute()
        return f"Successfully booked '{title}'! Calendar Link: {event_result.get('htmlLink')}"

    except Exception as e:
        return f"FUNCTION ERROR: API operation rejected: {e}"
