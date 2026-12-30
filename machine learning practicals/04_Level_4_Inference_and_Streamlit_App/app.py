from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / 'cleaned_sales.csv'
BUNDLE_PATH = BASE_DIR / 'model_bundle.pkl'

st.set_page_config(page_title='Sales Prediction AI App', layout='wide')
st.title('Sales Prediction AI App')


@st.cache_data
def load_data():
    return pd.read_csv(DATA_PATH)


def _train_fallback_bundle(df: pd.DataFrame) -> dict:
    """Rebuild the tuned model when model_bundle.pkl was pickled on another scikit-learn version."""
    x = pd.get_dummies(df[['category', 'tier', 'quantity']], drop_first=True)
    y = df['amount_clean']
    x_train, _, y_train, _ = train_test_split(x, y, test_size=0.2, random_state=42)
    mask = y_train.notna()
    model = RandomForestRegressor(n_estimators=200, max_depth=6, random_state=42)
    model.fit(x_train[mask], y_train[mask])
    return {'model': model, 'columns': list(x.columns)}


@st.cache_resource
def load_bundle():
    try:
        return joblib.load(BUNDLE_PATH)
    except (TypeError, ValueError, AttributeError, ModuleNotFoundError, ImportError):
        return _train_fallback_bundle(load_data())


df = load_data()
bundle = load_bundle()

categories = sorted(df['category'].dropna().unique().tolist())
tiers = ['High', 'Standard']

with st.sidebar:
    st.header('Order Parameters')
    with st.form('prediction_form'):
        category = st.selectbox('Category', categories, index=categories.index('Electronics') if 'Electronics' in categories else 0)
        tier = st.selectbox('Revenue Tier', tiers, index=0)
        qty = st.number_input('Order Quantity', min_value=1, max_value=100, value=5)
        submitted = st.form_submit_button('Predict', type='primary', width='stretch')

if submitted or 'last_pred' not in st.session_state:
    input_data = {
        'quantity': qty,
        f'category_{category}': 1,
        f'tier_{tier}': 1,
    }
    row = pd.DataFrame([input_data]).reindex(columns=bundle['columns'], fill_value=0)
    pred = float(bundle['model'].predict(row)[0])
    st.session_state['last_pred'] = pred
    st.session_state['last_inputs'] = (category, tier, int(qty))

pred_val = st.session_state['last_pred']
pred_cat, pred_tier, pred_qty = st.session_state['last_inputs']

col1, col2, col3, col4 = st.columns(4)
col1.metric('Predicted Revenue', f'Rs. {pred_val:,.2f}')
col2.metric('Total Orders', f'{len(df):,}')
col3.metric('Total Revenue', f"Rs. {df['amount_clean'].sum():,.0f}")
col4.metric('Average Order Value', f"Rs. {df['amount_clean'].mean():,.2f}")

st.success(f'Predicted Revenue: Rs. {pred_val:,.2f}  |  Category: {pred_cat}  |  Tier: {pred_tier}  |  Quantity: {pred_qty}')

st.subheader('Training Data Insights')
chart_col1, chart_col2 = st.columns(2)
with chart_col1:
    st.caption('Total Revenue by Category')
    st.bar_chart(df.groupby('category')['amount_clean'].sum())
with chart_col2:
    st.caption('Monthly Revenue Trend')
    st.bar_chart(df.groupby('month')['amount_clean'].sum())

st.subheader('Cleaned Sales Dataset Preview')
st.dataframe(df, width='stretch')
