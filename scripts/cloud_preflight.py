"""Read-only release preflight. Writes setting names and readiness, never credential values."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path


def gcloud(*arguments):
    executable=shutil.which('gcloud.cmd') or shutil.which('gcloud')
    if not executable: raise RuntimeError('Google Cloud CLI is required')
    result=subprocess.run([executable,*arguments,'--format=json'],capture_output=True,text=True,timeout=60)
    if result.returncode: raise RuntimeError('Cloud read failed; check project access and CLI authentication')
    return json.loads(result.stdout)


def inspect(project,region,service):
    row=gcloud('run','services','describe',service,'--project',project,'--region',region)
    template=row['spec']['template']
    settings={item['name']:item.get('value') for item in template['spec']['containers'][0].get('env',[])}
    required=['FIREBASE_WEB_API_KEY','FIREBASE_AUTH_DOMAIN','FIREBASE_PROJECT_ID','FIREBASE_WEB_APP_ID','GCS_BUCKET','ERP_GCS_BUCKET']
    checks={
        'required_settings':not any(not settings.get(key) for key in required),
        'native_firestore':settings.get('USE_FIRESTORE')=='1',
        'fixture_data_disabled':settings.get('BOLO_ALLOW_DEMO_DATA')=='0',
        'secure_cookies':settings.get('BOLO_COOKIE_SECURE')=='1',
        'internal_erp_enabled':settings.get('BOLO_INTERNAL_ERP')=='1',
        'single_instance':template.get('metadata',{}).get('annotations',{}).get('autoscaling.knative.dev/maxScale')=='1',
    }
    storage={}
    for bucket in sorted({settings.get('GCS_BUCKET'),settings.get('ERP_GCS_BUCKET')}-{None,''}):
        try:
            metadata=gcloud('storage','buckets','describe','gs://'+bucket,'--project',project)
            storage[bucket]={'public_access_prevention':metadata.get('public_access_prevention')=='enforced',
                'uniform_access':metadata.get('uniform_bucket_level_access') is True,
                'versioning':metadata.get('versioning_enabled') is True}
        except RuntimeError: storage[bucket]={'readable':False}
    return {'project':project,'service':service,'url':row.get('status',{}).get('url'),
        'checks':checks,'missing_settings':[key for key in required if not settings.get(key)],
        'bucket_checks':storage,'configured_release_ready':all(checks.values()),
        'not_verified':['Firebase SMS regions and authorized domains','runtime service-account bucket access','live model quota','Gemini Enterprise app access and secure text companion registration','microphone field acceptance','restore against a real Cloud Storage bucket'],
        'mode':'read only; no resource, IAM, billing or deployment changes'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',required=True)
    parser.add_argument('--region',default='asia-south1')
    parser.add_argument('--service',default='bolo')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    report=inspect(args.project,args.region,args.service)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
