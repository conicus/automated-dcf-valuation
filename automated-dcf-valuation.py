import yfinance as yf
import pandas as pd
import warnings
import argparse
import sys

# Suppress pandas FutureWarnings for clean console output
warnings.simplefilter(action='ignore', category=FutureWarning)

class ValuationConfig:
    """
    Configuration constants for the DCF model.
    Currently optimized for the Indian Equity Market.
    """
    MARKET_RISK_PREMIUM = 0.075     # 7.5% MRP for Indian markets (includes Country Risk Premium)
    CORPORATE_TAX_RATE = 0.2517     # ~25.17% effective Indian corporate tax rate
    TERMINAL_GROWTH_RATE = 0.045    # 4.5% long-term growth (tracks Indian GDP/Inflation)
    PROJECTION_YEARS = 5            # Standard 5-year explicit forecast period


def fetch_financial_data(ticker_symbol: str) -> dict:
    """
    Pulls required financial data from Yahoo Finance.
    
    Args:
        ticker_symbol (str): The stock ticker (e.g., 'RELIANCE.NS').
        
    Returns:
        dict: A dictionary containing all necessary raw financial data.
    """
    print(f"Fetching financial data for {ticker_symbol}...")
    ticker = yf.Ticker(ticker_symbol)
    
    inc_stmt = ticker.financials
    bal_sheet = ticker.balance_sheet
    cash_flow = ticker.cashflow
    info = ticker.info
    
    current_price = info.get('currentPrice', info.get('regularMarketPrice'))
    shares_out = info.get('sharesOutstanding')
    beta = info.get('beta', 1.0) # Fallback to market beta of 1.0
    
    if not current_price or not shares_out:
        raise ValueError(f"Critical market data (price or shares) missing for {ticker_symbol}. Check if the ticker is correct.")

    def get_latest(df, keys, default=0.0):
        """Helper function to safely extract the most recent yearly data."""
        if df is None or df.empty:
            return default
        for key in keys:
            if key in df.index:
                val = df.loc[key].iloc[0]
                if pd.notna(val):
                    return float(val)
        return default

    data = {
        'price': current_price,
        'shares_outstanding': shares_out,
        'beta': beta,
        # Income Statement
        'revenue': get_latest(inc_stmt, ['Total Revenue']),
        'interest_expense': get_latest(inc_stmt, ['Interest Expense', 'Interest Expense Non Operating']),
        # Balance Sheet
        'total_debt': get_latest(bal_sheet, ['Total Debt']),
        'total_cash': get_latest(bal_sheet, ['Cash And Cash Equivalents', 'Total Cash']),
        # Cash Flow
        'operating_cash_flow': get_latest(cash_flow, ['Operating Cash Flow']),
        'capex': get_latest(cash_flow, ['Capital Expenditure']) 
    }
    
    # Calculate Historical Unlevered Free Cash Flow (FCF)
    data['historical_fcf'] = data['operating_cash_flow'] - abs(data['capex'])
    
    return data


def get_risk_free_rate() -> float:
    """
    Uses the India 10-Year Government Bond Yield as a proxy for the Risk-Free Rate.
    """
    print("Fetching macroeconomic data...")
    # ^IN10YT is the standard ticker for Indian 10Y Yield on Yahoo Finance
    tnx = yf.Ticker("^IN10YT") 
    hist = tnx.history(period="5d")
    
    if hist.empty:
        print("  [Warning] Could not fetch India 10-Yr Bond Yield dynamically. Defaulting to 6.8%.")
        return 0.068
        
    rfr = hist['Close'].iloc[-1] / 100 
    return float(rfr)


def calculate_wacc(data: dict, rfr: float) -> float:
    """
    Calculates the Weighted Average Cost of Capital (WACC).
    """
    # 1. Cost of Equity (CAPM)
    cost_of_equity = rfr + (data['beta'] * ValuationConfig.MARKET_RISK_PREMIUM)
    
    # 2. Cost of Debt (Capped at 15% to prevent data anomalies)
    if data['total_debt'] > 0:
        cost_of_debt = abs(data['interest_expense']) / data['total_debt']
    else:
        cost_of_debt = 0.0
    cost_of_debt = min(cost_of_debt, 0.15)
    
    # 3. Capital Structure Weights
    equity_value = data['price'] * data['shares_outstanding']
    total_capital = equity_value + data['total_debt']
    
    weight_equity = equity_value / total_capital
    weight_debt = data['total_debt'] / total_capital
    
    # 4. WACC Calculation (incorporating the tax shield on debt)
    wacc = (weight_equity * cost_of_equity) + (weight_debt * cost_of_debt * (1 - ValuationConfig.CORPORATE_TAX_RATE))
    
    return wacc


def run_dcf(data: dict, wacc: float) -> dict:
    """
    Projects Future Free Cash Flows, calculates Terminal Value, and bridges to Equity Value.
    """
    # Maintain current FCF margin, defaulting to 15% if revenue is missing/zero
    fcf_margin = data['historical_fcf'] / data['revenue'] if data['revenue'] > 0 else 0.15
    assumed_revenue_growth = 0.08  # Assuming an 8% baseline revenue growth for emerging market projections
    
    projected_fcfs = []
    current_revenue = data['revenue']
    
    # 1. Project explicit FCFs
    for year in range(1, ValuationConfig.PROJECTION_YEARS + 1):
        proj_rev = current_revenue * (1 + assumed_revenue_growth) ** year
        proj_fcf = proj_rev * fcf_margin
        projected_fcfs.append(proj_fcf)
        
    # 2. Present Value of Projected FCFs
    pv_of_fcfs = sum(fcf / ((1 + wacc) ** (i + 1)) for i, fcf in enumerate(projected_fcfs))
        
    # 3. Terminal Value (Perpetuity Growth Method)
    final_year_fcf = projected_fcfs[-1]
    terminal_value = (final_year_fcf * (1 + ValuationConfig.TERMINAL_GROWTH_RATE)) / (wacc - ValuationConfig.TERMINAL_GROWTH_RATE)
    pv_of_terminal_value = terminal_value / ((1 + wacc) ** ValuationConfig.PROJECTION_YEARS)
    
    # 4. Enterprise Value Bridge
    enterprise_value = pv_of_fcfs + pv_of_terminal_value
    equity_value = enterprise_value + data['total_cash'] - data['total_debt']
    
    # 5. Intrinsic Value
    intrinsic_value_per_share = equity_value / data['shares_outstanding']
    
    return {
        'wacc': wacc,
        'terminal_value': terminal_value,
        'enterprise_value': enterprise_value,
        'equity_value': equity_value,
        'intrinsic_value': intrinsic_value_per_share,
        'current_price': data['price']
    }


def print_summary(ticker: str, results: dict):
    """Outputs a clean, readable valuation summary to the console."""
    print(f"\n{'='*45}")
    print(f" DCF VALUATION SUMMARY: {ticker.upper()}")
    print(f"{'='*45}")
    print(f" WACC:                   {results['wacc']:.2%}")
    print(f" Terminal Value (PV):    ₹ {results['terminal_value']:,.0f}")
    print(f" Enterprise Value:       ₹ {results['enterprise_value']:,.0f}")
    print(f" Equity Value:           ₹ {results['equity_value']:,.0f}")
    print(f"{'-'*45}")
    print(f" Current Market Price:   ₹ {results['current_price']:.2f}")
    print(f" Intrinsic Value/Share:  ₹ {results['intrinsic_value']:.2f}")
    print(f"{'='*45}")
    
    upside = (results['intrinsic_value'] / results['current_price']) - 1
    if upside > 0:
        print(f" Conclusion: UNDERVALUED by {upside:.1%}")
    else:
        print(f" Conclusion: OVERVALUED by {abs(upside):.1%}")
    print(f"{'='*45}\n")


if __name__ == "__main__":
    # Setup Argument Parser for CLI execution
    parser = argparse.ArgumentParser(description="Run an automated DCF valuation on a target stock.")
    parser.add_argument("ticker", type=str, nargs="?", default="RELIANCE.NS", 
                        help="The stock ticker symbol (e.g., RELIANCE.NS, TCS.NS). Defaults to RELIANCE.NS.")
    
    args = parser.parse_args()
    target_ticker = args.ticker
    
    try:
        # Pipeline Execution
        financial_data = fetch_financial_data(target_ticker)
        risk_free_rate = get_risk_free_rate()
        wacc = calculate_wacc(financial_data, risk_free_rate)
        valuation_results = run_dcf(financial_data, wacc)
        
        print_summary(target_ticker, valuation_results)
        
    except Exception as e:
        print(f"\n[Error] Model execution failed: {e}")
        sys.exit(1)
