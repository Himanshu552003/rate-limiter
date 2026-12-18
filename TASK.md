Backend Internship Task: Link Shortening & Access Control System


Context & Problem

We are building an internal link-sharing tool for our marketing team. Recently, public link shorteners caused two issues for us:
1. Bots abuse link creation and flood our database with spam links.
2. Our team has no visibility into how many times a shared link was actually opened or when it was last accessed.
Your goal is to design and build the backend service to solve this.
Timeframe: 24 Hours
Tech Stack: Python (FastAPI or Flask) + SQLite or PostgreSQL.
Rule: Do not use third-party rate-limiting libraries. Implement the protection logic yourself using core Python.

What the System Must Do

1. Link Creation:
	• Users can submit a valid web URL and get back a short, shareable link.
	• Users may optionally request a custom name for their short link. If that name is already taken, reject it cleanly.
	• If no custom name is given, generate a unique short code automatically.
2. Spam Protection:
	• To prevent abuse, a single client/IP should not be allowed to create more than 5 short links per minute.
	• When blocked, tell the client to slow down and how many seconds to wait before trying again.
	• Opening/visiting existing short links must never be blocked by this limit.
3. Redirection & Tracking:
	• Visiting a short link redirects the user to the original destination URL.
	• Every valid visit should be recorded so we know total visits and recent visit timestamps.
	• Visiting a link that doesn't exist should return an appropriate response.
4. Link Insights:
	• Team members can check a short code to see its original URL, creation time, total clicks, and recent access timestamps.

Submission

Reply with:
1. GitHub Repository Link (include clear instructions on how to run it locally).
2. Short Demo Video (3–5 mins): Show the APIs working live, walk through your code structure, and explain how you approached designing the system and handling edge cases.