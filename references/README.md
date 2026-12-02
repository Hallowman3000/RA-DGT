# Research references

The two papers below were inspected as user-supplied arXiv v1 PDFs. They provide methodological evidence. Task scope and requirements come from the user request. This index links to the upstream copies so the repository does not need PDF duplicates.

## Dynamic Grid Trading

Kai-Yuan Chen, Kai-Hsin Chen and Jyh-Shing Roger Jang (2025), *Dynamic Grid Trading Strategy: From Zero Expectation to Market Outperformance*. Sections 1.1–1.2 define the traditional geometric grid, its boundary behavior and the historical inputs. Section 2's zero-expectation result holds under the paper's assumptions, including a symmetric price process and no fees. Section 3.1 and Algorithm 1 recenter on a boundary break, with capital recovery and redeployment at the upper break and retained inventory plus accumulated grid proceeds as newly available principal at the lower break. The backtest uses one-minute BTC and ETH spot candles from Binance between January 2021 and July 2024, at most one transaction per minute, and a fee based on an OKX maker tier. [arXiv v1](https://arxiv.org/abs/2506.11921v1)

RA-DGT will study a finite-budget M5 adaptation. Costs, quote-side marks, observable execution opportunities, position limits, and instrument assumptions must be held fixed across E1 and E2. The paper's stated returns apply to its own data and assumptions. Reusing its reset rule does not establish that the result transfers to the available quote bars or represents any particular broker instrument.

## Hierarchical Hidden Markov Models

Lennart Oelschläger and Timo Adam (2020), *Detecting bearish and bullish markets in financial time series using hierarchical hidden Markov models*. Section 2.1 models a coarse Markov chain that selects the fine HMM for each chunk. That selected model has its own initial distribution, transitions and emissions. Section 2.2 evaluates the coarse forward recursion using the coarse density times the selected fine chunk likelihood, then pursues numerical maximum likelihood. Section 2.3 presents retrospective decoding. Section 3 uses daily log returns at the fine scale and average returns over 30 trading days at the coarse scale. Section 4 acknowledges the dependence created by taking those averages from the fine-scale returns. [arXiv v1](https://arxiv.org/abs/2007.14874v1)

RA-DGT will distinguish paper-form likelihood checks from M5 adaptations. A completed M5 block or retrospective Viterbi path is unavailable at earlier time points. A coarse aggregate deterministically computed from the fine observations cannot add an independent density term when both are included. If no separately defensible coarse observation can be defined, use the fine likelihood conditioned on its coarse state in the M5 variant, explicitly label the omitted density term and retain the genuine nested dependency. Validate the published two-factor recursion on synthetic data with both factors defined.

## Financial data structures and validation

Marcos López de Prado (2018), *Advances in Financial Machine Learning*, Wiley. The project identifies Chapter 2 for financial data structures, Chapter 7 for cross-validation, and Chapters 11 and 12 for backtesting. The supplied RA-DGT Financial Machine Learning Knowledge Base is an independent reading companion. It explicitly says the original book was not supplied or inspected for the PDF. Its descriptions informed the sampling and validation assumptions. Exact chapter reproduction remains unverified. [Publisher](https://www.wiley.com/en-us/Advances+in+Financial+Machine+Learning-p-9781119482086)

For later comparison, define time bars, count-based tick bars and event-imbalance bars as separate outputs. Validate any tick-imbalance implementation against reviewed hand-built event sequences. Historical M5 candles identify no signed sequence of trades or quote updates.
