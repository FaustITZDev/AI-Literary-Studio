class SceneConflict(ValueError):
    code = "conflict"
    http_status = 409

class DraftChanged(SceneConflict):
    code = "draft_changed"

class ContextChanged(SceneConflict):
    code = "context_changed"

class ConsentRequired(PermissionError):
    code = "consent"
    http_status = 422

class Limit(ValueError):
    code = "budget"
    http_status = 422

class BudgetLimit(PermissionError):
    code = "budget"
    http_status = 422

class JobBusy(ValueError):
    code = "jobs_busy"
    http_status = 409

class JobMissing(ValueError):
    code = "missing"
    http_status = 404

class ProviderFailure(RuntimeError):
    http_status = 422
    code = "provider"

    def __init__(self, message, code="provider", retry_after=None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after

class IncompleteResponse(ValueError):
    code = "provider_incomplete"
    http_status = 422

class PromptEcho(IncompleteResponse):
    code = "provider_echo"

MESSAGES = {
    "invalid": "Check the selected scene, role and settings.",
    "internal": "Studio could not finish this request. Check the project and available disk space.",
    "conflict": "The project changed. Review the current version before trying again.",
    "draft_changed": "The newer scene was not overwritten. Open Recovery to compare copies.",
    "context_changed": "The context changed. Inspect the new payload before sending.",
    "consent": "Confirm the current context and destination before sending.",
    "budget": "Review the model's context limit, cost warning or spending cap.",
    "jobs_busy": "Two model jobs are running. Wait or stop one.",
    "missing": "The project, scene or job is no longer available.",
    "provider": "Check the configured provider and model.",
    "provider_auth": "The provider did not accept the credentials or account.",
    "provider_rate_limit": "The provider is rate limiting this connection. Wait before trying again.",
    "provider_connect": "Could not finish the connection. Check the endpoint; a sent cloud request may still be billed.",
    "provider_incomplete": "The model stopped before completing the response. No editable proposal was created.",
    "provider_echo": "The model repeated request instructions instead of writing prose. No editable proposal was created.",
    "interrupted": "The previous session stopped. No request was resent.",
    "result_recoverable": "The answer is saved locally. Reopen or retry saving it without calling the model.",
    "start_failed": "The request was not run. Reopen the job and review the current context.",
}

def job_error(exc):
    code = getattr(exc,"code",None)
    if code not in MESSAGES:
        if isinstance(exc, (FileNotFoundError, KeyError)):
            code = "missing"
        elif isinstance(exc, PermissionError):
            code = "consent"
        elif isinstance(exc, (ValueError,TypeError)):
            code = "invalid"
        else:
            code = "internal"
    return code, MESSAGES[code]

