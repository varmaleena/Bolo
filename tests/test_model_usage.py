from types import SimpleNamespace as N
from agents.firestore_schema import get_store
from gateway.competition_evidence import record_model_usage, usage_summary


def test_usage_metadata_is_summed_and_priced_per_transaction():
    tenant='usage-tenant'
    live=N(prompt_token_count=1000,response_token_count=500,thoughts_token_count=0,
           prompt_tokens_details=[N(modality='MediaModality.AUDIO',token_count=800)],response_tokens_details=[N(modality='AUDIO',token_count=500)])
    record_model_usage('voice','gemini-3.8-live',live,tenant)
    record_model_usage('voice','gemini-3.8-live',live,tenant)
    record_model_usage('documents','gemini-3.5-flash',N(prompt_token_count=2000,candidates_token_count=300,thoughts_token_count=100),tenant)
    record_model_usage('voice','gemini-3.8-live',None,tenant)
    summary=usage_summary(get_store(),tenant,2)
    assert summary['input_tokens']==4000 and summary['output_tokens']==1400 and summary['responses']==3
    # voice: 2*(200*0.75 + 800*3 + 500*12)/1e6 = 0.0171 ; documents: (2000*1.5 + 400*9)/1e6 = 0.0066
    assert summary['cost_usd']==0.0237 and abs(summary['cost_usd_per_transaction']-0.01185)<=0.0001
    assert summary['tokens_per_transaction']==2700.0
