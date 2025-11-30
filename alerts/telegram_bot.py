"""
Telegram Bot - Sends alerts to Telegram

Provides real-time notifications for ICT trading setups.
"""
import asyncio
import logging
from typing import List, Optional
from datetime import datetime

from telegram import Bot, Update
from telegram.ext import Application, CommandHandler, ContextTypes
from telegram.constants import ParseMode

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ALERT_TEMPLATES
from .conditions import Alert, AlertType, SetupAlert, AlertPriority

logger = logging.getLogger(__name__)


class TelegramAlertBot:
    """
    Telegram bot for sending trading alerts
    """

    def __init__(self, token: str = None, chat_id: str = None):
        self.token = token or TELEGRAM_BOT_TOKEN
        self.chat_id = chat_id or TELEGRAM_CHAT_ID
        self.bot: Optional[Bot] = None
        self.app: Optional[Application] = None

        if self.token:
            self.bot = Bot(token=self.token)

    async def initialize(self):
        """Initialize the bot with command handlers"""
        if not self.token:
            logger.warning("Telegram bot token not configured")
            return

        self.app = Application.builder().token(self.token).build()

        # Add command handlers
        self.app.add_handler(CommandHandler("start", self.cmd_start))
        self.app.add_handler(CommandHandler("status", self.cmd_status))
        self.app.add_handler(CommandHandler("pairs", self.cmd_pairs))
        self.app.add_handler(CommandHandler("help", self.cmd_help))

        logger.info("Telegram bot initialized")

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command"""
        chat_id = update.effective_chat.id
        await update.message.reply_text(
            f"🤖 *ICT Alert Bot Active*\n\n"
            f"Your Chat ID: `{chat_id}`\n\n"
            f"Commands:\n"
            f"/status - Check bot status\n"
            f"/pairs - Show monitored pairs\n"
            f"/help - Show help message",
            parse_mode=ParseMode.MARKDOWN
        )

    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /status command"""
        from ict import session_analyzer

        session_info = session_analyzer.get_session_summary()

        status_emoji = "🟢" if session_info['is_trading_time'] else "🔴"

        active_sessions = ", ".join([s.name for s in session_info['active_sessions']]) or "None"

        await update.message.reply_text(
            f"{status_emoji} *Bot Status*\n\n"
            f"Time: `{session_info['current_time'].strftime('%Y-%m-%d %H:%M')} UTC`\n"
            f"Day: {session_info['day_of_week']}\n"
            f"Active Sessions: {active_sessions}\n"
            f"Trading Time: {'Yes' if session_info['is_trading_time'] else 'No'}\n"
            f"{'⚠️ ' + session_info['avoid_reason'] if session_info['is_avoid_time'] else ''}",
            parse_mode=ParseMode.MARKDOWN
        )

    async def cmd_pairs(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /pairs command"""
        from config import PAIRS

        pairs_list = "\n".join([f"• {p.symbol} ({p.market.value})" for p in PAIRS])

        await update.message.reply_text(
            f"📊 *Monitored Pairs*\n\n{pairs_list}",
            parse_mode=ParseMode.MARKDOWN
        )

    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command"""
        await update.message.reply_text(
            "📚 *ICT Alert Bot Help*\n\n"
            "*Alert Types:*\n"
            "🔄 CHoCH - Change of Character\n"
            "📊 BOS - Break of Structure\n"
            "🧱 OB - Order Block\n"
            "📐 FVG - Fair Value Gap\n"
            "💧 Sweep - Liquidity Sweep\n"
            "🎯 Setup - Full ICT Setup\n\n"
            "*Priority Levels:*\n"
            "🟢 Low - Informational\n"
            "🟡 Medium - Worth watching\n"
            "🟠 High - Potential opportunity\n"
            "🔴 Critical - High-probability setup\n\n"
            "*Remember:*\n"
            "Always check your trading checklist before entering!",
            parse_mode=ParseMode.MARKDOWN
        )

    def _format_alert(self, alert: Alert) -> str:
        """Format alert for Telegram message"""
        if isinstance(alert, SetupAlert):
            return self._format_setup_alert(alert)

        template_key = alert.type.value
        template = ALERT_TEMPLATES.get(template_key)

        if template:
            try:
                return template.format(
                    symbol=alert.symbol,
                    timeframe=alert.timeframe,
                    time=alert.timestamp.strftime('%H:%M UTC'),
                    **alert.data
                )
            except KeyError:
                pass

        # Fallback format
        priority_emoji = {
            AlertPriority.LOW: "🟢",
            AlertPriority.MEDIUM: "🟡",
            AlertPriority.HIGH: "🟠",
            AlertPriority.CRITICAL: "🔴",
        }

        return (
            f"{priority_emoji.get(alert.priority, '⚪')} *{alert.message}*\n"
            f"━━━━━━━━━━━━━━━\n"
            f"Pair: `{alert.symbol}`\n"
            f"Timeframe: `{alert.timeframe}`\n"
            f"Time: `{alert.timestamp.strftime('%H:%M UTC')}`"
        )

    def _format_setup_alert(self, alert: SetupAlert) -> str:
        """Format full setup alert"""
        direction_emoji = "🟢" if alert.bias.value == "bullish" else "🔴"
        confluence_str = "\n".join(alert.confluence_factors)

        rr_warning = "" if alert.rr_ratio >= 2 else "\n⚠️ R:R below minimum!"

        return (
            f"🎯 *ICT SETUP DETECTED*\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"Pair: `{alert.symbol}`\n"
            f"Bias: {direction_emoji} {alert.bias.value.upper()}\n"
            f"Entry Zone: `{alert.entry_zone_low:.5f}` - `{alert.entry_zone_high:.5f}`\n"
            f"Stop Loss: `{alert.stop_loss:.5f}`\n"
            f"Take Profit: `{alert.take_profit:.5f}`\n"
            f"R:R: `{alert.rr_ratio:.1f}`{rr_warning}\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"*Confluence:*\n{confluence_str}\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"⚠️ Check your checklist before entering!"
        )

    async def send_alert(self, alert: Alert) -> bool:
        """Send a single alert to Telegram"""
        if not self.bot or not self.chat_id:
            logger.warning("Telegram not configured, skipping alert")
            return False

        try:
            message = self._format_alert(alert)
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message,
                parse_mode=ParseMode.MARKDOWN
            )
            logger.info(f"Alert sent: {alert.type.value} for {alert.symbol}")
            return True

        except Exception as e:
            logger.error(f"Failed to send alert: {e}")
            return False

    async def send_alerts(self, alerts: List[Alert]) -> int:
        """
        Send multiple alerts

        Returns number of successfully sent alerts
        """
        if not alerts:
            return 0

        sent = 0
        for alert in alerts:
            # Sort by priority - send critical first
            pass

        # Sort alerts by priority (highest first)
        sorted_alerts = sorted(alerts, key=lambda a: a.priority.value, reverse=True)

        for alert in sorted_alerts:
            if await self.send_alert(alert):
                sent += 1
            # Small delay between messages to avoid rate limiting
            await asyncio.sleep(0.5)

        return sent

    async def send_custom_message(self, message: str) -> bool:
        """Send a custom message"""
        if not self.bot or not self.chat_id:
            return False

        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message,
                parse_mode=ParseMode.MARKDOWN
            )
            return True
        except Exception as e:
            logger.error(f"Failed to send message: {e}")
            return False

    async def send_startup_message(self):
        """Send message when bot starts"""
        from config import PAIRS

        pairs_str = ", ".join([p.symbol for p in PAIRS])

        await self.send_custom_message(
            f"🚀 *ICT Alert Bot Started*\n\n"
            f"Monitoring: {pairs_str}\n"
            f"Time: `{datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC`\n\n"
            f"Use /help for commands"
        )

    async def run_polling(self):
        """Run bot in polling mode (for receiving commands)"""
        if not self.app:
            await self.initialize()

        if self.app:
            await self.app.run_polling()


# Singleton instance
telegram_bot = TelegramAlertBot()


async def alert_callback(alerts: List[Alert]):
    """Callback function for scanner to send alerts"""
    await telegram_bot.send_alerts(alerts)
