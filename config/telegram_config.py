"""
Telegram Bot Configuration

Setup Instructions:
1. Open Telegram and search for @BotFather
2. Send /newbot and follow the instructions
3. Copy the bot token and paste it below
4. Start a chat with your bot and send any message
5. Run get_chat_id() function below to get your chat ID
"""
import os
from dotenv import load_dotenv

load_dotenv()

# Telegram Bot Token (from @BotFather)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

# Your Chat ID (run get_chat_id() to find this)
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")


# Alert message templates
ALERT_TEMPLATES = {
    "choch": """
🔄 *CHoCH Detected*
━━━━━━━━━━━━━━━
Pair: `{symbol}`
Timeframe: `{timeframe}`
Direction: {direction}
Price: `{price}`
Time: `{time}`
━━━━━━━━━━━━━━━
Action: Look for entry on LTF
""",

    "bos": """
📊 *Break of Structure*
━━━━━━━━━━━━━━━
Pair: `{symbol}`
Timeframe: `{timeframe}`
Direction: {direction}
Broken Level: `{level}`
Price: `{price}`
━━━━━━━━━━━━━━━
Trend continuation confirmed
""",

    "order_block": """
🧱 *Order Block Formed*
━━━━━━━━━━━━━━━
Pair: `{symbol}`
Timeframe: `{timeframe}`
Type: {ob_type}
Zone: `{zone_start}` - `{zone_end}`
Status: Unmitigated
━━━━━━━━━━━━━━━
Watch for price to return
""",

    "fvg": """
📐 *Fair Value Gap*
━━━━━━━━━━━━━━━
Pair: `{symbol}`
Timeframe: `{timeframe}`
Type: {fvg_type}
Gap: `{gap_start}` - `{gap_end}`
Size: `{size_pips}` pips
━━━━━━━━━━━━━━━
Potential rebalancing zone
""",

    "liquidity_sweep": """
💧 *Liquidity Swept*
━━━━━━━━━━━━━━━
Pair: `{symbol}`
Timeframe: `{timeframe}`
Side: {side}
Level: `{level}`
Sweep Size: `{sweep_pips}` pips
━━━━━━━━━━━━━━━
Watch for reversal!
""",

    "setup_alert": """
🎯 *ICT SETUP DETECTED*
━━━━━━━━━━━━━━━━━━━
Pair: `{symbol}`
Bias: {bias}
Entry Zone: `{entry_zone}`
Stop Loss: `{stop_loss}`
Take Profit: `{take_profit}`
R:R: `{rr_ratio}`
━━━━━━━━━━━━━━━━━━━
Confluence:
{confluence_list}
━━━━━━━━━━━━━━━━━━━
⚠️ Check your checklist before entering!
""",

    "kill_zone_start": """
⏰ *Kill Zone Active*
━━━━━━━━━━━━━━━
Session: {session}
Time: {time} UTC
Pairs: {pairs}
━━━━━━━━━━━━━━━
High probability trading window
""",
}


async def get_chat_id():
    """
    Helper function to get your chat ID.
    Run this after sending a message to your bot.
    """
    import aiohttp

    if not TELEGRAM_BOT_TOKEN:
        print("Error: Set TELEGRAM_BOT_TOKEN first")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"

    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            data = await response.json()

    if data.get("result"):
        for update in data["result"]:
            if "message" in update:
                chat_id = update["message"]["chat"]["id"]
                print(f"Your Chat ID: {chat_id}")
                return chat_id
    else:
        print("No messages found. Send a message to your bot first.")
        return None


if __name__ == "__main__":
    import asyncio
    asyncio.run(get_chat_id())
