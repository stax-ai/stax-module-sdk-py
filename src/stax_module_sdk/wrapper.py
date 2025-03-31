# See LICENSE.md file in project root directory

import os
import json
import shutil
import signal
import logging
import traceback
from queue import Queue
from datetime import datetime
from logging.handlers import RotatingFileHandler, QueueHandler, QueueListener
from retry_requests import retry, RSession

from .Stax import Stax

sess = retry(RSession(timeout=30), retries=3)

def log(*args):
    print("[" + str(datetime.now()) + "]", *args)

# Centralized logger setup
def setup_logger():
    """
    Central Logger Configuration
    Setup handler, formatter, and queue for logging.
    """
    log_queue = Queue()

    # File handler with rotation
    file_handler = RotatingFileHandler('job.log', maxBytes=1e6, backupCount=3)
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s')
    file_handler.setFormatter(file_formatter)

    # Console handler for real-time logs
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s')
    console_handler.setFormatter(console_formatter)

    # Queue handler for asynchronous logging
    queue_handler = QueueHandler(log_queue)

    # Root logger configuration
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(queue_handler)

    # Listener thread for processing logs from the queue
    listener = QueueListener(log_queue, file_handler, console_handler)
    listener.start()

    return root_logger, listener

def result(obj):
    with open('response.json', 'w') as f:
        json.dump(obj, f)

# Initialize Logger Globally 
logger, log_listener = setup_logger()

# Define module wrapper decorator
def def_module(module_id:str, module_key:str):
    def wrapper(app):
        def inner(*args, **kwargs):
            TEST = "test" in kwargs and kwargs["test"]

            # Setup keyboard interrupt handler (if worker is killed)
            signal.signal(signal.SIGINT, signal.default_int_handler)

            # Load request.json file
            if not os.path.exists('request.json'):
                raise Exception("Missing request.json file.")

            with open('request.json') as f:
                req = json.load(f)

            try:
                logger.info("Loading request.json:", req)
                job:str = req["jobId"]
                team:str = req["teamId"]
                document:str = req["documentId"]
                stack:str = req["stackId"]
                step:str = req["stepId"]
                stepN:str = req["step"]
                config:list[dict] = req["config"]

            except:
                logger.error("Error loading request.json:", req)
                raise Exception("Missing required fields in request.json.")

            # Step identifier to report status to the Stax.ai API
            report = {
                "step": stepN,
                "stepId": step,
                "stack": stack,
            }

            # Instantiate a Stax.ai API object
            stax = Stax(
                module_id=module_id,
                module_key=module_key,
                team_id=team,
                document=document,
                api_url=os.getenv('STAX_API_URL', default='https://api.stax.ai')
            )

            try:
                # before we even try to do anything else, let's try to set the startTime value in the job object in the DB.
                # we will send a stax api request over to the job/start endpoint. If the job already is running or
                # completed already then it will return a 429 error, if not it will be 200 and we can continue on 
                # with the code. 
                if not TEST:
                    try:
                        # note that job_start_res isn't used anywhere but we'll keep it here for debugging purposes.
                        stax.post('/job/start/', {"jobId": job})
    
                    except Exception as e:
                        if '429' in str(e):
                            log("Job not found or job is running / completed for job ID:", job)
                            exit()

                log("Started job:", job)
                logger.info("Started job:", job)    
                
                # Call module/app function
                count = app(stax, document, stack, team, config)

                # Finished job, post result to Stax.ai API
                result({ "status": "Complete", "units": count })
                if not TEST:
                    stax.post('/job/complete/' + job, {
                        **report,
                        "count": count
                    })

                log("Completed job:", job)
                logger.info("Completed job:", job)

            except KeyboardInterrupt:
                log("SIGINT Received. Stopping job:", job)
                result({ "status": "Killed" })

                # Let the Stax.ai API know what happened so it can handle it
                if not TEST:
                    stax.post('/job/complete/' + job, {
                        **report,
                        "error": "Automate module worker was stopped. This job should be retried shortly."
                    })

                exit()

            except Exception as e:
                log("Error in job:", job)
                trace = traceback.format_exc()
                print(trace)

                error = {
                    "error": str(e),
                    "traceback": str(trace)
                }
                result({ "status": "Error", **error })

                # Report error to the Stax.ai API
                if not TEST:
                    stax.post('/job/complete/' + job, {
                        **report,
                        **error
                    })

            finally:
                # Delete tmp working directory
                logger.info("Cleaning up tmp directory")
                if os.path.exists('./tmp'):
                    shutil.rmtree('./tmp')

        return inner
    return wrapper