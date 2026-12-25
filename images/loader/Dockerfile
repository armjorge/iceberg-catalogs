# Build input for the private deploy workflow. A computer does not build or push this image.
FROM public.ecr.aws/lambda/python:3.12

COPY handler.py ${LAMBDA_TASK_ROOT}/handler.py

CMD ["handler.handler"]
