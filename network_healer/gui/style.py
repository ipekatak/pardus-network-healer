"""Uygulama stili. Sistem temasını ezmeden yalnızca vurgu yapılan yerleri biçimler."""

STYLESHEET = """
QFrame#banner {
    border-radius: 10px;
    background: #f1f3f4;
    border: 1px solid #dadce0;
}
QFrame#banner[state="ok"]      { background: #e8f5e9; border-color: #a5d6a7; }
QFrame#banner[state="fault"]   { background: #fdecea; border-color: #ef9a9a; }
QFrame#banner[state="unknown"] { background: #fff4e0; border-color: #ffcc80; }
QFrame#banner[state="checking"]{ background: #e8f0fe; border-color: #aecbfa; }

QFrame#card {
    border-radius: 10px;
    border: 1px solid #dadce0;
    background: palette(base);
}
QFrame#sep { background: #ececec; }

QFrame#result {
    border-radius: 8px;
    border: 1px solid #dadce0;
}
QFrame#result[outcome="ok"]  { background: #e8f5e9; border-color: #a5d6a7; }
QFrame#result[outcome="bad"] { background: #fdecea; border-color: #ef9a9a; }

QFrame#mockbar {
    background: #fff8c5;
    border: 1px dashed #d4a72c;
    border-radius: 6px;
}

QPushButton { padding: 7px 16px; }
QPushButton#primary {
    background: #1a73e8;
    color: white;
    border: none;
    border-radius: 6px;
    font-weight: 600;
    padding: 8px 20px;
}
QPushButton#primary:hover   { background: #1765cc; }
QPushButton#primary:pressed { background: #1557b0; }
QPushButton#primary:disabled { background: #c6d4ea; color: #f5f7fa; }

QProgressBar { border: none; background: #e8eaed; border-radius: 3px; }
QProgressBar::chunk { background: #1a73e8; border-radius: 3px; }
"""
