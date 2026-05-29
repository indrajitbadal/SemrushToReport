import streamlit as st
import pandas as pd
import plotly.express as px
import json
import os
import io
from openai import OpenAI
from datetime import datetime, timedelta

# ==================== DATA PARSER (1=ISSUE PRESENT) ====================#
def parse_wide_audit_data(uploaded_file):
    try:
        if uploaded_file.name.endswith('.csv'):
            df = pd.read_csv(uploaded_file)
        else:
            df = pd.read_excel(uploaded_file)
        
        if df.empty: return None

        url_col = df.columns[0]
        issue_cols = df.columns[1:]
        summary_list = []
        
        for col in issue_cols:
            affected_rows = df[df[col].astype(str).str.strip() == '1']
            affected_urls = affected_rows[url_col].dropna().unique().tolist()
            count = len(affected_urls)
            
            if count > 0:
                summary_list.append({
                    "Issue": col,
                    "URL_List": affected_urls,
                    "Affected_Count": count,
                    "Category": "Technical SEO",
                    "Impact": "High" if count > (len(df) * 0.2) else "Medium",
                    "Effort": "Medium"
                })
        
        summary_df = pd.DataFrame(summary_list)
        if not summary_df.empty:
            return summary_df.sort_values(by='Affected_Count', ascending=False).head(20)
        return None
    except Exception as e:
        st.error(f"Error: {e}")
        return None

# ==================== EXCEL GENERATOR ====================#
def generate_consolidated_excel(issue_summary):
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        # Summary Sheet
        summary_export = issue_summary[['Issue', 'Affected_Count', 'Category', 'Impact', 'Effort']].copy()
        summary_export.to_excel(writer, sheet_name='Summary', index=False)
        
        # Individual Issue Sheets
        for _, row in issue_summary.iterrows():
            issue_name = str(row['Issue'])[:31].replace(':', '') # Excel sheet name limit
            df_urls = pd.DataFrame({"Affected URLs": row['URL_List']})
            df_urls.to_excel(writer, sheet_name=issue_name, index=False)
            
    return output.getvalue()

# ==================== APP SETUP ====================
st.set_page_config(page_title="SEO Agent Pro 7.0", layout="wide")
API_KEY = st.secrets.get("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=API_KEY) if API_KEY else None

# ==================== SIDEBAR ====================
with st.sidebar:
    st.title("⚙️ Project Controls")
    start_date = st.date_input("Project Start Date", datetime.now())
    duration_weeks = st.slider("Duration (Weeks)", 4, 52, 12)
    st.divider()
    st.subheader("💰 Resource Rates ($/hr)")
    mgr_r = st.number_input("SEO Manager", 20)
    exp_r = st.number_input("SEO Expert", 10)
    ana_r = st.number_input("SEO Analyst", 5)
    rates = {"Manager": mgr_r, "Expert": exp_r, "Analyst": ana_r}

# ==================== MAIN UI ====================
st.title("🚀 SEO Strategy & Implementation Agent")

uploaded_file = st.file_uploader("Upload Audit File (1=Issue, 0=Clean)", type=["csv", "xlsx"])

if uploaded_file:
    issue_summary = parse_wide_audit_data(uploaded_file)
    
    if issue_summary is not None:
        # --- STEP 1: INSPECTOR & DOWNLOADS ---
        st.header("🔍 Step 1: Issue & URL Inspector")
        
        col_dl1, col_dl2 = st.columns(2)
        with col_dl1:
            selected_issue_name = st.selectbox("🎯 Select an Issue to Inspect:", options=issue_summary['Issue'].tolist())
            selected_row = issue_summary[issue_summary['Issue'] == selected_issue_name].iloc[0]
            
            issue_dl_df = pd.DataFrame({"Affected URLs": selected_row['URL_List']})
            st.download_button(
                label=f"📥 Download Selected: {selected_issue_name}",
                data=issue_dl_df.to_csv(index=False),
                file_name=f"{selected_issue_name.replace(' ', '_')}_URLs.csv",
                mime="text/csv",
                use_container_width=True
            )

        with col_dl2:
            st.info("Consolidated Export")
            excel_data = generate_consolidated_excel(issue_summary)
            st.download_button(
                label="📥 Download ALL Issues (Excel with Sheets)",
                data=excel_data,
                file_name="SEO_Audit_Consolidated_Report.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

        c1, c2 = st.columns([1, 3])
        c1.metric("URLs Affected", selected_row['Affected_Count'])
        with c2:
            with st.expander("Preview URL List"): 
                st.write(selected_row['URL_List'])

        st.divider()

        # --- STEP 2: PRIORITIZATION ---
        st.header("🎯 Step 2: Finalize Scope & Weights")
        selected_tasks = []
        cols = st.columns(2)
        
        for i, row in issue_summary.iterrows():
            target_col = cols[0] if i < (len(issue_summary)/2) else cols[1]
            with target_col:
                is_selected = st.checkbox(f"**{row['Issue']}** ({row['Affected_Count']})", value=True, key=f"chk_{i}")
                if is_selected:
                    with st.expander("Strategy Tweaks"):
                        imp = st.select_slider(f"Impact##{i}", options=["Low", "Medium", "High"], value=row['Impact'], key=f"imp_{i}")
                        eff = st.select_slider(f"Effort##{i}", options=["Low", "Medium", "High"], value=row['Effort'], key=f"eff_{i}")
                        selected_tasks.append({"task": row['Issue'], "impact": imp, "effort": eff, "urls": row['Affected_Count']})

        # --- STEP 3: AI SCHEDULING & EDITABLE GANTT ---
        if st.button("🚀 Run AI Project Planner", type="primary", use_container_width=True):
            prompt = f"""
            System: Senior SEO Project Manager.
            Tasks to Schedule: {len(selected_tasks)} tasks over {duration_weeks} weeks.
            Data: {json.dumps(selected_tasks)}
            Return JSON ONLY:
            {{ "tasks": [ {{ "task": "Name", "start_week": 1, "end_week": 2, "impact": "High", "mgr_hours": 2, "exp_hours": 8, "ana_hours": 4 }} ] }}
            """
            
            with st.spinner("🤖 AI Planning..."):
                response = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    response_format={"type": "json_object"}
                )
                plan = json.loads(response.choices[0].message.content)
                st.session_state['df_plan'] = pd.DataFrame(plan['tasks'])

        if 'df_plan' in st.session_state:
            st.header("📅 Step 3: Roadmap & Timeline Editor")
            st.markdown("💡 *Edit the 'start_week' or 'end_week' in the table below to adjust the Gantt chart.*")

            # Editable Table
            edited_df = st.data_editor(
                st.session_state['df_plan'],
                column_config={
                    "start_week": st.column_config.NumberColumn("Start Week", min_value=1, max_value=duration_weeks),
                    "end_week": st.column_config.NumberColumn("End Week", min_value=1, max_value=duration_weeks),
                },
                use_container_width=True,
                key="editor"
            )

            # Update Calculations based on edits
            edited_df['Start'] = edited_df['start_week'].apply(lambda x: start_date + timedelta(weeks=x-1))
            edited_df['Finish'] = edited_df['end_week'].apply(lambda x: start_date + timedelta(weeks=x))
            edited_df['Total_Hours'] = edited_df['mgr_hours'] + edited_df['exp_hours'] + edited_df['ana_hours']
            edited_df['Task_Cost'] = (edited_df['mgr_hours'] * mgr_r) + (edited_df['exp_hours'] * exp_r) + (edited_df['ana_hours'] * ana_r)

            # Visualization
            fig = px.timeline(
                edited_df, x_start="Start", x_end="Finish", y="task", color="impact",
                color_discrete_map={"High": "#E63946", "Medium": "#F4A261", "Low": "#2A9D8F"},
                hover_data=["mgr_hours", "exp_hours", "ana_hours", "Task_Cost"]
            )
            fig.update_yaxes(autorange="reversed")
            project_finish_date = start_date + timedelta(weeks=duration_weeks)
            fig.update_xaxes(range=[start_date, project_finish_date], type='date')
            fig.update_layout(height=max(400, len(edited_df) * 45))
            st.plotly_chart(fig, use_container_width=True)

            # Financial Breakdown
            st.header("💰 Financial Summary")
            c_h, c_c = st.columns(2)
            c_h.metric("Total Project Hours", f"{edited_df['Total_Hours'].sum():.1f} hrs")
            c_c.metric("Estimated Total Investment", f"${edited_df['Task_Cost'].sum():,.2f}")

            st.download_button("📥 Export Final Plan", edited_df.to_csv(index=False), "seo_final_roadmap.csv")
