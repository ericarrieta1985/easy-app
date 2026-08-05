export interface EmploymentRecord {
  position: number;
  title: string;
  employer: string;
  from_date: string;
  to_date: string;
  hours_per_week: number;
  fte_months: number;
  duties: string;
}

export interface SkillGap {
  skill: string;
  duty_statement_reference: string;
  why_missing: string;
  tip: string;
}

export interface ExperienceTip {
  job_title: string;
  current_snippet: string;
  suggested_approach: string;
  example_language: string;
}

export interface CompareResponse {
  candidate: {
    applicant_name: string;
    calcareer_id: string;
    exam_titles: string;
    employment_records: EmploymentRecord[];
    licenses_and_certifications: string;
    total_fte_months: number;
  };
  duty_statement: {
    filename: string;
    job_control_id: string;
    classification_title: string;
    working_title: string;
    position_number: string;
    summary: string;
  };
  review: {
    overall_assessment: string;
    coverage_summary: string;
    skill_gaps: SkillGap[];
    experience_tips: ExperienceTip[];
    professionalization_tips: string[];
    important_reminders: string[];
  };
  report_html: string;
}
