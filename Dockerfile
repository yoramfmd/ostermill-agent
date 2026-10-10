FROM python:3.12-slim
WORKDIR /app
RUN useradd --create-home --uid 10001 ostermill
COPY --chown=ostermill:ostermill ostermill/ /app/ostermill/
COPY --chown=ostermill:ostermill spec/ /app/spec/
COPY --chown=ostermill:ostermill data/ /app/data/
COPY --chown=ostermill:ostermill evals/ /app/evals/
RUN mkdir /app/.runtime && chown ostermill:ostermill /app/.runtime
USER ostermill
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "-m", "ostermill"]
CMD ["run", "--case", "C01", "--provider", "offline"]
