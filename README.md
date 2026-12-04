## github-telegram-bot

A basic Telegram bot that sends you updates on a repo you own. Or have access to create a webhook to. But other than that, it's pretty useful!

### How to use (a Powershell guide)
*borrowed from [groq-telegram-chatbot](https://github.com/Nut2026/groq-telegram-chatbot/blob/main/main.py)*

#### To run (as a Powershell user here's your Powershell manual):
1. Run `uvicorn main:app --reload` in one terminal.
2. Run `ngrok http 8000` in a second terminal.
3. And if you haven't registered a webhook yet, open a third terminal and go 
`curl.exe -X POST "https://api.telegram.org/botYOUR_BOT_TOKEN/setWebhook" -d "url=YOUR_NGROK_URL/webhook"`.
Don't forget to replace YOUR_BOT_TOKEN from @BotFather and YOUR_NGROK_URL from the second terminal!
4. Go to a repo you own > Settings > Webhooks > Create a new webhook > And paste in YOUR_NGROK_URL in Payload URL. Set Content type to `application/json`, and paste in a random Secret - ideally the one created as suggested in the `.env.example` here. 
5. I like to select 'Send me everything' but if you like the bot to send only `push` events, feel free to go with the first option!

#### nostalgia then
![A log then!](assets/a-log-then.jpg)

fun fact: github-telegram-bot was previously named github-notify-bot. no big change, right?

#### github-telegram-bot now
![A log now :)](assets/a-log-now.jpg)

a bit of refactoring! useful points, check! relevance, check! still unsure? check that out, [here](https://github.com/Nut2026/nuz-zealous-a-portfolio)!
