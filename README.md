# Automated DCF Valuation Model
Automated Discounted Cash Flow (DCF) model using Python and yfinance.

## The "Why"
If you've ever built a Discounted Cash Flow (DCF) model in Excel, you know that 80% of the time is spent manually pulling historical data from SEC filings and 20% is spent doing the actual analysis. 

I built this Python project to flip that ratio. This script automates the heavy lifting of fundamental equity valuation—pulling the financials, calculating WACC, and projecting cash flows—so the focus can stay on the assumptions that actually drive a company's value.

## What It Does
Instead of manually updating spreadsheets, this tool:
* **Fetches the latest data**: Connects to Yahoo Finance (`yfinance`) to instantly grab a company's Income Statement, Balance Sheet, and Cash Flow Statement.
* **Calculates the Cost of Capital on the fly:** Automatically derives WACC by calculating the Cost of Equity (via CAPM) and Cost of Debt using the company's real financial metrics.
* **Finds the Intrinsic Value:** Bridges Enterprise Value to Equity Value (factoring in current cash and debt) to output a final, implied share price.

## The Math Behind the Code
I designed this to align with standard finance conventions, not just write a cool coding script. Here is how it handles the core math:
* **Free Cash Flow:** Calculated simply as Operating Cash Flow minus CapEx, then projected forward using historical growth margins.
* **CAPM:** Uses the 10-year US Treasury yield as a baseline risk-free rate, grabs the live Beta, and factors in a standard market risk premium to find the Cost of Equity.
* **Terminal Value:** Uses the Perpetuity Growth Method, assuming a conservative 2.5% long-term economic growth rate.
