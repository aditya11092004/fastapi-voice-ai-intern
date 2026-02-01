import asyncio
import random
from typing import Callable, TypeVar, Any
from app.config import settings
import logging

logger = logging.getLogger(__name__)

T = TypeVar('T')


async def exponential_backoff_retry(
    func: Callable[..., T],
    *args,
    max_attempts: int = None,
    initial_delay: float = None,
    max_delay: float = None,
    jitter: float = None,
    **kwargs
) -> T:
    """
    Execute a function with exponential backoff retry strategy.
    
    Args:
        func: Async function to execute
        *args: Positional arguments for func
        max_attempts: Maximum number of retry attempts
        initial_delay: Initial delay in seconds
        max_delay: Maximum delay between retries
        jitter: Random jitter factor (0-1)
        **kwargs: Keyword arguments for func
    
    Returns:
        Result from successful function execution
    
    Raises:
        Last exception if all retries fail
    """
    max_attempts = max_attempts or settings.MAX_RETRY_ATTEMPTS
    initial_delay = initial_delay or settings.INITIAL_RETRY_DELAY
    max_delay = max_delay or settings.MAX_RETRY_DELAY
    jitter = jitter or settings.RETRY_JITTER
    
    last_exception = None
    
    for attempt in range(1, max_attempts + 1):
        try:
            result = await func(*args, **kwargs)
            
            if attempt > 1:
                logger.info(
                    f"Retry successful on attempt {attempt}/{max_attempts} "
                    f"for {func.__name__}"
                )
            
            return result
            
        except Exception as e:
            last_exception = e
            
            if attempt == max_attempts:
                logger.error(
                    f"All {max_attempts} retry attempts failed for {func.__name__}: {str(e)}"
                )
                raise
            
            # Calculate exponential backoff delay
            delay = min(initial_delay * (2 ** (attempt - 1)), max_delay)
            
            # Add jitter to prevent thundering herd
            if jitter > 0:
                jitter_amount = delay * jitter * random.random()
                delay = delay + jitter_amount
            
            logger.warning(
                f"Attempt {attempt}/{max_attempts} failed for {func.__name__}: {str(e)}. "
                f"Retrying in {delay:.2f}s..."
            )
            
            await asyncio.sleep(delay)
    
    # Should never reach here, but just in case
    if last_exception:
        raise last_exception
