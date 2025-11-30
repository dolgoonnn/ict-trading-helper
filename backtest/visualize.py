"""
Backtest Visualization

Creates charts and reports from backtest results.
"""
import pandas as pd
import numpy as np
from typing import List, Optional
from datetime import datetime

try:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    PLOTLY_AVAILABLE = True
except ImportError:
    PLOTLY_AVAILABLE = False

try:
    import mplfinance as mpf
    import matplotlib.pyplot as plt
    MPL_AVAILABLE = True
except ImportError:
    MPL_AVAILABLE = False

from .engine import BacktestResult, Trade, TradeStatus


class BacktestVisualizer:
    """
    Creates visualizations for backtest results
    """

    def __init__(self, result: BacktestResult):
        self.result = result

    def print_summary(self):
        """Print text summary of backtest results"""
        r = self.result

        print("\n" + "=" * 50)
        print(f"BACKTEST RESULTS: {r.symbol}")
        print("=" * 50)
        print(f"Period: {r.start_date.strftime('%Y-%m-%d')} to {r.end_date.strftime('%Y-%m-%d')}")
        print(f"Timeframe: {r.timeframe}")
        print("-" * 50)

        print(f"\n{'ACCOUNT':^50}")
        print("-" * 50)
        print(f"Initial Balance:     ${r.initial_balance:,.2f}")
        print(f"Final Balance:       ${r.final_balance:,.2f}")
        print(f"Net P&L:             ${r.final_balance - r.initial_balance:,.2f}")
        print(f"Return:              {((r.final_balance / r.initial_balance) - 1) * 100:.2f}%")

        print(f"\n{'TRADES':^50}")
        print("-" * 50)
        print(f"Total Trades:        {r.total_trades}")
        print(f"Winning Trades:      {r.winning_trades}")
        print(f"Losing Trades:       {r.losing_trades}")
        print(f"Win Rate:            {r.win_rate * 100:.1f}%")

        print(f"\n{'PERFORMANCE':^50}")
        print("-" * 50)
        print(f"Average Win:         ${r.avg_win:.2f}")
        print(f"Average Loss:        ${r.avg_loss:.2f}")
        print(f"Average R:R:         {r.avg_rr:.2f}")
        print(f"Profit Factor:       {r.profit_factor:.2f}")
        print(f"Expectancy:          ${r.expectancy:.2f}")

        print(f"\n{'RISK':^50}")
        print("-" * 50)
        print(f"Max Drawdown:        ${r.max_drawdown:.2f} ({r.max_drawdown_percent:.1f}%)")
        print(f"Max Consec. Losses:  {r.max_consecutive_losses}")

        print("\n" + "=" * 50)

    def plot_equity_curve(self, save_path: Optional[str] = None):
        """Plot equity curve using Plotly"""
        if not PLOTLY_AVAILABLE:
            print("Plotly not installed. Run: pip install plotly")
            return None

        fig = go.Figure()

        # Equity curve
        fig.add_trace(go.Scatter(
            y=self.result.equity_curve,
            mode='lines',
            name='Equity',
            line=dict(color='blue', width=2)
        ))

        # Add starting balance line
        fig.add_hline(
            y=self.result.initial_balance,
            line_dash="dash",
            line_color="gray",
            annotation_text="Starting Balance"
        )

        # Mark trades
        trade_indices = []
        trade_colors = []
        trade_texts = []

        for i, trade in enumerate(self.result.trades):
            if i < len(self.result.equity_curve):
                trade_indices.append(i)
                color = 'green' if trade.status == TradeStatus.WIN else 'red'
                trade_colors.append(color)
                trade_texts.append(f"{trade.direction}: {trade.pnl_r:.1f}R")

        fig.update_layout(
            title=f"Equity Curve - {self.result.symbol}",
            xaxis_title="Trade #",
            yaxis_title="Account Balance ($)",
            template="plotly_white",
            hovermode='x unified'
        )

        if save_path:
            fig.write_html(save_path)
            print(f"Saved equity curve to {save_path}")

        return fig

    def plot_trade_distribution(self, save_path: Optional[str] = None):
        """Plot distribution of trade results"""
        if not PLOTLY_AVAILABLE:
            print("Plotly not installed. Run: pip install plotly")
            return None

        r_multiples = [t.pnl_r for t in self.result.trades]

        fig = go.Figure()

        fig.add_trace(go.Histogram(
            x=r_multiples,
            nbinsx=20,
            name='Trade Distribution',
            marker_color=['green' if r > 0 else 'red' for r in r_multiples]
        ))

        fig.add_vline(x=0, line_dash="dash", line_color="black")

        fig.update_layout(
            title=f"Trade Distribution (R-Multiples) - {self.result.symbol}",
            xaxis_title="R-Multiple",
            yaxis_title="Frequency",
            template="plotly_white"
        )

        if save_path:
            fig.write_html(save_path)

        return fig

    def plot_monthly_returns(self, save_path: Optional[str] = None):
        """Plot monthly returns heatmap"""
        if not PLOTLY_AVAILABLE or not self.result.trades:
            return None

        # Group trades by month
        monthly_pnl = {}
        for trade in self.result.trades:
            if trade.exit_time:
                month_key = trade.exit_time.strftime('%Y-%m')
                monthly_pnl[month_key] = monthly_pnl.get(month_key, 0) + trade.pnl

        if not monthly_pnl:
            return None

        months = list(monthly_pnl.keys())
        returns = list(monthly_pnl.values())

        colors = ['green' if r > 0 else 'red' for r in returns]

        fig = go.Figure(go.Bar(
            x=months,
            y=returns,
            marker_color=colors
        ))

        fig.update_layout(
            title=f"Monthly P&L - {self.result.symbol}",
            xaxis_title="Month",
            yaxis_title="P&L ($)",
            template="plotly_white"
        )

        if save_path:
            fig.write_html(save_path)

        return fig

    def create_trade_log(self) -> pd.DataFrame:
        """Create DataFrame of all trades"""
        trades_data = []

        for i, trade in enumerate(self.result.trades, 1):
            trades_data.append({
                '#': i,
                'Entry Time': trade.entry_time,
                'Exit Time': trade.exit_time,
                'Direction': trade.direction,
                'Entry': trade.entry_price,
                'Exit': trade.exit_price,
                'SL': trade.stop_loss,
                'TP': trade.take_profit,
                'P&L': trade.pnl,
                'R': trade.pnl_r,
                'Status': trade.status.value,
            })

        return pd.DataFrame(trades_data)

    def generate_report(self, output_dir: str = "backtest_results"):
        """Generate full HTML report"""
        import os
        os.makedirs(output_dir, exist_ok=True)

        # Print summary
        self.print_summary()

        # Generate plots
        self.plot_equity_curve(f"{output_dir}/equity_curve.html")
        self.plot_trade_distribution(f"{output_dir}/trade_distribution.html")
        self.plot_monthly_returns(f"{output_dir}/monthly_returns.html")

        # Save trade log
        trade_log = self.create_trade_log()
        trade_log.to_csv(f"{output_dir}/trade_log.csv", index=False)

        print(f"\nReport saved to {output_dir}/")


def visualize_result(result: BacktestResult):
    """Helper function to visualize backtest result"""
    viz = BacktestVisualizer(result)
    viz.print_summary()
    return viz
