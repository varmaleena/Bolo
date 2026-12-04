import { useSyncExternalStore } from 'react';
import { getIdentity,subscribeIdentity } from './identity';
export function useIdentity(){return useSyncExternalStore(subscribeIdentity,getIdentity,getIdentity);}
export function useMembership(){const identity=useIdentity();return identity?.memberships.find(row=>row.tenant_id===identity.tenant_id);}
