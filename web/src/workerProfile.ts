export const supportedLanguages = ['English','Hinglish','हिंदी','తెలుగు','தமிழ்'] as const;
export function hasWorkerProfile(member: {name?:string;job_role?:string;language?:string;access_role?:string;status?:string}|undefined,organization: {id?:string;name?:string}|null|undefined) {
  return member?.access_role==='employee' && member.status==='active' && !!member.name?.trim() && !!member.job_role?.trim() && supportedLanguages.includes(member.language as typeof supportedLanguages[number]) && !!organization?.id && !!organization.name?.trim();
}
export function workerEntryView(complete:boolean,saved:string) {
  if (!complete) return 'onboard';
  return 'phone';
}
