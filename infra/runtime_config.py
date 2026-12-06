"""Validate public deployment settings before provisioning any cloud resources."""
import json
import os
import sys
from pathlib import Path


def configuration(env):
    required=('FIREBASE_WEB_API_KEY','FIREBASE_AUTH_DOMAIN','FIREBASE_PROJECT_ID','FIREBASE_WEB_APP_ID','GCS_BUCKET')
    missing=[key for key in required if not env.get(key,'').strip()]
    if missing: raise ValueError('Required deployment settings: '+', '.join(missing))
    project=env.get('PROJECT_ID','work-511514')
    if env['FIREBASE_PROJECT_ID']!=project: raise ValueError('Firebase and runtime project must match')
    optional=('BOLO_PUBLIC_DEMO','BOLO_DEMO_WORKSPACES_PER_HOUR','BOLO_INTERNAL_ERP','BOLO_PUBLIC_ORIGINS','BOLO_SMTP_HOST','BOLO_SMTP_PORT','BOLO_SMTP_USER','BOLO_EMAIL_FROM','WHATSAPP_PHONE_NUMBER_ID','WHATSAPP_GRAPH_VERSION','BOLO_WHATSAPP_TEMPLATE','BOLO_WHATSAPP_TEMPLATE_LANGUAGE')
    return {**{key:env[key] for key in required},'ERP_GCS_BUCKET':env.get('ERP_GCS_BUCKET') or env['GCS_BUCKET'],'GOOGLE_CLOUD_PROJECT':project,'BOLO_LIVE_MODELS':'1','BOLO_ALLOW_DEMO_DATA':'0','USE_FIRESTORE':'1','BOLO_COOKIE_SECURE':'1',**{key:env[key] for key in optional if env.get(key)}}


if __name__=='__main__':
    try: config=configuration(os.environ)
    except ValueError as exc: sys.exit(str(exc))
    target=Path(sys.argv[1]);target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(config),encoding='utf-8')
