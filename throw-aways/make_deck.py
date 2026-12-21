

from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
blank_layout = prs.slide_layouts[6]

BG = RGBColor(11, 15, 25)
CARD = RGBColor(19, 26, 42)
ACCENT = RGBColor(56, 189, 248)
GOLD = RGBColor(250, 204, 21)
TEXT = RGBColor(226, 232, 240)
MUTED = RGBColor(148, 163, 184)

def add_slide(title, subtitle, bullets, tag="SILK (SLK) • SILK LABS, INC."):
    slide = prs.slides.add_slide(blank_layout)
    bg = slide.background.fill
    bg.solid()
    bg.fore_color.rgb = BG

    # Top tag
    tb_tag = slide.shapes.add_textbox(Inches(0.7), Inches(0.45), Inches(11.9), Inches(0.35))
    tf_tag = tb_tag.text_frame
    p_tag = tf_tag.paragraphs[0]
    p_tag.text = tag
    p_tag.font.size = Pt(11)
    p_tag.font.bold = True
    p_tag.font.color.rgb = GOLD

    # Title
    tb_title = slide.shapes.add_textbox(Inches(0.7), Inches(0.85), Inches(11.9), Inches(0.7))
    tf_title = tb_title.text_frame
    p_title = tf_title.paragraphs[0]
    p_title.text = title
    p_title.font.size = Pt(30)
    p_title.font.bold = True
    p_title.font.color.rgb = TEXT

    # Subtitle
    tb_sub = slide.shapes.add_textbox(Inches(0.7), Inches(1.55), Inches(11.9), Inches(0.5))
    tf_sub = tb_sub.text_frame
    p_sub = tf_sub.paragraphs[0]
    p_sub.text = subtitle
    p_sub.font.size = Pt(16)
    p_sub.font.color.rgb = ACCENT

    # Card container
    card = slide.shapes.add_shape(1, Inches(0.7), Inches(2.2), Inches(11.93), Inches(4.7))
    card.fill.solid()
    card.fill.fore_color.rgb = CARD
    card.line.color.rgb = RGBColor(31, 43, 68)

    # Bullets
    tb_body = slide.shapes.add_textbox(Inches(1.05), Inches(2.45), Inches(11.2), Inches(4.2))
    tf_body = tb_body.text_frame
    tf_body.word_wrap = True
    for i, item in enumerate(bullets):
        p = tf_body.paragraphs[0] if i == 0 else tf_body.add_paragraph()
        p.text = f"•  {item}"
        p.font.size = Pt(17)
        p.font.color.rgb = TEXT
        p.space_after = Pt(14)

SLIDES = [
    (
        "SILK (SLK): Sovereign-Grade Layer-1 Settlement Network",
        "Post-Quantum Security • AI Mempool Defense • Global Banking & Gold Rails",
        [
            "Entity: Silk Labs, Inc. (Delaware C-Corp) — Pre-Seed Investor Presentation (v2.0)",
            "Vision: Uniting institutional banking compliance, physical gold price discovery (SLK/XAU), and global financial inclusion",
            "Status: Working v1.0.0-alpha Layer-1 prototype, live explorer console, and trained AI Sentinel active today",
            "Mission: Establish Silk as the premier cross-border settlement rail from emerging markets to G7 institutions"
        ],
    ),
    (
        "The Structural Divide in Global Money",
        "Why neither legacy banking nor first-generation crypto can power global commerce",
        [
            "Traditional Banking (SWIFT): 2–5 day settlement delays, 5%–7% remittance fees, and fragmented manual compliance",
            "First-Gen Crypto (BTC / ETH / SOL): Vulnerable to quantum Shor's algorithm (ECDSA) and constant wallet-drainer exploits",
            "Regulatory Deadlock: Regulated banks cannot legally settle on anonymous chains lacking ISO 20022, AML, and Travel Rule rails",
            "Volatility Barrier: Small nations and everyday merchants cannot run payroll or groceries on a volatile speculative token"
        ],
    ),
    (
        "The Solution: Silk (SLK) Sovereign Layer-1",
        "Four institutional breakthroughs engineered directly into Block 0",
        [
            "1.0-Second Single-Slot Finality (SilkBFT-PoS): Deterministic, irreversible settlement at 10,000+ TPS",
            "Defense-in-Depth Post-Quantum Security: Hybrid Ed25519 + NIST ML-DSA-65 signatures & ML-KEM-1024 validator mesh",
            "Programmable Banking Compliance: Protocol-native zk-KYC tiers, ISO 20022 messaging, and automated Travel Rule",
            "Autonomous AI Immune System: Deterministic ML Sentinel intercepting exploits in  $1,000), and OFAC screening",
            "Offline Edge Accessibility: Signed NFC/QR hardware vouchers and USSD/SMS feature-phone gateways for low-connectivity regions"
        ],
    ),
]


SLIDES.extend([
    (
        "Phased Global Market Penetration Strategy",
        "Sequenced expansion from commodity pairing to sovereign sandboxes and G7 banking",
        [
            "Phase 1 — Commodity & Gold Pairing (SLK/XAU): Establish transparent spot price discovery against tokenized gold and metals",
            "Phase 2 — Emerging-Market Sovereign Sandboxes: Enter progressive jurisdictions (Caribbean, Commonwealth, Africa) as a <0.1% remittance rail",
            "Phase 3 — GBP & USD Institutional Corridors: Partner with FCA (London) & U.S. trusts for 1:1 sGBP/sUSD custodial reserve backing",
            "Phase 4 — Enterprise Cards & Physical Hubs: Issue Silk Visa/Mastercard cards (Apple Pay / Google Pay), online banking UI, and physical branches"
        ],
    ),
    (
        "Bootstrapping Liquidity From Zero",
        "How Silk Labs, Inc. seeds deep SLK/XAU and SLK/sUSD markets capital-efficiently",
        [
            "1. Pre-Seed Treasury Seed: Allocate $250k–$500k of raised capital to acquire tokenized gold (PAXG/XAUT) paired with SLK from the 25% Liquidity Vault",
            "2. Institutional Market Makers: Lend SLK from the Liquidity Vault to tier-1 market makers (Wintermute, B2C2) who supply matching gold/USD/GBP depth",
            "3. DEX Liquidity Mining: Incentivize external gold and stablecoin holders to deposit into SLK/XAU pools in exchange for SLK yield",
            "4. 1:1 Custodial Minting: Partner banks wire USD/GBP into segregated trusts to mint sUSD/sGBP on demand with zero upfront balance-sheet cost"
        ],
    ),
    (
        "Institutional Tokenomics (1,000,000,000 SLK Fixed Supply)",
        "80% dedicated to sovereign adoption, liquidity, and security • Multi-year insider vesting",
        [
            "35% (350,000,000 SLK) — Ecosystem & Sovereign Grants: Central bank pilots, World Bank/IFC inclusion programs, offline infrastructure",
            "25% (250,000,000 SLK) — Public Liquidity & Market Making: SLK/XAU gold pools, exchange order books, and FX liquidity provisioning",
            "20% (200,000,000 SLK) — Validator Staking Rewards Vault: Multi-decade consensus security incentives",
            "12% Core Protocol Treasury (4-yr vesting, 1-yr cliff) & 8% Seed/Strategic Investors (3-yr vesting, 1-yr cliff)"
        ],
    ),
    (
        "Competitive Landscape: Why Silk Wins",
        "Built from scratch for the post-quantum, regulated institutional era",
        [
            "vs. SWIFT / Correspondent Banks: 1-second settlement vs. 2–5 days; <$0.001 cost vs. 5%–7% FX & wire fees",
            "vs. Bitcoin & Ethereum: Quantum-resistant ML-DSA-65 + Ed25519 vs. vulnerable ECDSA; native ISO 20022 & zk-KYC vs. zero compliance",
            "vs. Ripple (XRP) & Stellar (XLM): Active AI Mempool Sentinel defense + post-quantum cryptography + offline NFC/USSD consumer rails",
            "Defensible Moat: Protocol-level AI security, gold-paired liquidity discovery, and sovereign regulatory alignment"
        ],
    ),
    (
        "24-Month Chronological Execution Roadmap",
        "Disciplined milestones engineered to compound investor and institutional momentum",
        [
            "Months 1–2 (Current): Incorporate Silk Labs, Inc. (Delaware C-Corp), finalize v1.0.0-alpha demo & AI Sentinel, recruit Rust/Go Co-Founder",
            "Months 2–4: Close $1.0M Pre-Seed round (SAFE + Token Warrant) and engage fintech/regulatory counsel",
            "Months 4–9: Build production Rust/Go Layer-1 (silk-testnet-1), run 24/7 AI Red-Team stress tests, complete third-party security audits",
            "Months 9–24: Launch silk-mainnet-1, seed SLK/XAU gold pool, enter first sovereign sandbox, and roll out sGBP/sUSD + Apple Pay cards"
        ],
    ),
    (
        "Pre-Seed Investment Opportunity ($1,000,000 Raise)",
        "Instrument: Delaware C-Corp SAFE + Pro-Rata SLK Token Warrant (3-Yr Vesting, 1-Yr Cliff)",
        [
            "45% ($450,000) — Core Protocol Engineering: Founding Rust/Go distributed systems team & production SilkBFT-PoS testnet",
            "25% ($250,000) — Initial SLK/XAU Gold & FX Liquidity Seed: Treasury gold reserve pairing & institutional market-maker onboarding",
            "15% ($150,000) — Cryptographic & Smart-Contract Audits: Independent verification of Hybrid PQC, consensus, and AI determinism",
            "15% ($150,000) — Legal, Regulatory Sandbox & Sovereign Pilots: Delaware C-Corp structuring, licensing, and London/sandbox travel"
        ],
    ),
])

for title, sub, bullets in SLIDES:
    add_slide(title, sub, bullets)

out_path = Path(__file__).resolve().parent / "docs" / "Silk_SLK_Investor_Pitch_Deck_v2.pptx"
out_path.parent.mkdir(parents=True, exist_ok=True)
prs.save(str(out_path))
print(f"Successfully generated: {out_path}")
