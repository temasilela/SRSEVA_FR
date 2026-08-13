"""Analytics functions for attendance data."""
from datetime import datetime, timedelta
import calendar
from collections import defaultdict

def calculate_date_range(period, date_str=None):
    """Calculate start and end dates based on period."""
    today = datetime.now().date()
    
    if not date_str:
        date_str = today.strftime('%Y-%m')
    
    year, month = map(int, date_str.split('-'))
    first_day = datetime(year, month, 1).date()
    
    if period == 'day':
        return first_day, first_day.replace(day=calendar.monthrange(year, month)[1])
    elif period == 'week':
        # Get the Monday of the first week and Sunday of the last week
        first_monday = first_day - timedelta(days=first_day.weekday())
        last_day = first_day.replace(day=calendar.monthrange(year, month)[1])
        last_sunday = last_day + timedelta(days=6 - last_day.weekday())
        return first_monday, last_sunday
    else:  # month
        return first_day, first_day.replace(day=calendar.monthrange(year, month)[1])

def get_analytics_data(db, class_name=None, period='month', date_str=None):
    """Get analytics data for the dashboard."""
    start_date, end_date = calculate_date_range(period, date_str)
    
    # Base query conditions
    conditions = ["date BETWEEN ? AND ?"]
    params = [start_date.isoformat(), end_date.isoformat()]
    
    if class_name:
        conditions.append("class_name = ?")
        params.append(class_name)
    
    where_clause = " AND ".join(conditions)
    
    # Get all attendance records for the period
    records = db.execute(f"""
        SELECT a.*, s.name, s.time_slot
        FROM attendance a
        LEFT JOIN students s ON a.student_id = s.student_id
        WHERE {where_clause}
        ORDER BY date, time_in
    """, params).fetchall()
    
    # Get total number of students
    total_students = db.execute(f"""
        SELECT COUNT(DISTINCT student_id) as count
        FROM students
        {' WHERE class_name = ?' if class_name else ''}
    """, [class_name] if class_name else []).fetchone()['count']
    
    # Calculate overview statistics
    total_records = len(records)
    present_count = sum(1 for r in records if r['status'] in ['Present', 'Checked In'])
    late_count = sum(1 for r in records if r['status'] in ['Present', 'Checked In'] and r['time_in'] > r['time_slot'])
    absent_count = total_records - present_count
    
    # Calculate attendance trend
    trend_data = defaultdict(lambda: {'present': 0, 'late': 0, 'absent': 0, 'total': 0})
    for record in records:
        date = record['date']
        trend_data[date]['total'] += 1
        if record['status'] in ['Present', 'Checked In']:
            if record['time_in'] and record['time_slot'] and record['time_in'] > record['time_slot']:
                trend_data[date]['late'] += 1
            else:
                trend_data[date]['present'] += 1
        else:
            trend_data[date]['absent'] += 1
    
    # Get top absentees
    student_absences = defaultdict(lambda: {'name': '', 'absences': 0, 'late': 0, 'total': 0})
    for record in records:
        student_absences[record['student_id']]['name'] = record['name']
        student_absences[record['student_id']]['total'] += 1
        if record['status'] not in ['Present', 'Checked In']:
            student_absences[record['student_id']]['absences'] += 1
        elif record['time_in'] and record['time_slot'] and record['time_in'] > record['time_slot']:
            student_absences[record['student_id']]['late'] += 1
    
    top_absentees = sorted(
        [{'name': data['name'], 'absences': data['absences']} 
         for data in student_absences.values()],
        key=lambda x: x['absences'],
        reverse=True
    )[:10]
    
    # Calculate per-student statistics
    student_stats = []
    for student_id, data in student_absences.items():
        total = data['total']
        absences = data['absences']
        late = data['late']
        present = total - absences
        attendance_pct = round((present / total * 100) if total > 0 else 0, 1)
        student_stats.append({
            'name': data['name'],
            'present': present,
            'late': late,
            'absent': absences,
            'total': total,
            'attendance': attendance_pct
        })
    
    # Sort by attendance percentage
    student_stats.sort(key=lambda x: x['attendance'], reverse=True)
    
    # Calculate per-class statistics
    class_stats = []
    if not class_name:
        class_records = defaultdict(lambda: {'present': 0, 'late': 0, 'absent': 0, 'total': 0})
        for record in records:
            cls = record['class_name']
            class_records[cls]['total'] += 1
            if record['status'] in ['Present', 'Checked In']:
                if record['time_in'] and record['time_slot'] and record['time_in'] > record['time_slot']:
                    class_records[cls]['late'] += 1
                else:
                    class_records[cls]['present'] += 1
            else:
                class_records[cls]['absent'] += 1
        
        for cls, data in class_records.items():
            total = data['total']
            if total > 0:
                class_stats.append({
                    'name': cls,
                    'attendance': round((data['present'] + data['late']) / total * 100, 1),
                    'onTime': round(data['present'] / total * 100, 1),
                    'late': round(data['late'] / total * 100, 1),
                    'absent': round(data['absent'] / total * 100, 1)
                })
    
    return {
        'ok': True,
        'overview': {
            'totalStudents': total_students,
            'avgAttendance': round(present_count / total_records * 100 if total_records > 0 else 0, 1),
            'lateArrivals': late_count,
            'totalAbsences': absent_count
        },
        'trend': {
            'dates': list(trend_data.keys()),
            'present': [d['present'] for d in trend_data.values()],
            'late': [d['late'] for d in trend_data.values()],
            'absent': [d['absent'] for d in trend_data.values()]
        },
        'topAbsentees': top_absentees,
        'studentStats': student_stats,
        'classStats': class_stats
    }