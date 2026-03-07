#!/usr/bin/env python3

import sqlite3

conn = sqlite3.connect('depression_crm.db')
cursor = conn.cursor()

# Check if audit_logs table exists
cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='audit_logs'")
table_exists = cursor.fetchone()

if table_exists:
    print("Audit_logs table exists")
    
    # Check table structure
    cursor.execute("PRAGMA table_info(audit_logs)")
    columns = cursor.fetchall()
    print("\nAudit_logs table structure:")
    for col in columns:
        print(f"  {col[1]} ({col[2]})")
    
    # Check if there are any existing audit logs
    cursor.execute('SELECT COUNT(*) FROM audit_logs')
    count = cursor.fetchone()[0]
    print(f"\nTotal audit logs: {count}")
    
    if count > 0:
        # Show sample data
        cursor.execute('SELECT user_id, action FROM audit_logs LIMIT 3')
        logs = cursor.fetchall()
        print("\nSample audit logs:")
        for log in logs:
            print(f"  user_id: {log[0]} (type: {type(log[0])}, length: {len(str(log[0]))}), action: {log[1]}")
else:
    print("Audit_logs table does not exist")

conn.close()