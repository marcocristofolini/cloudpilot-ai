# sqs module (approved: `aws-sqs-queue` v1.0.0)

Main queue + dead-letter queue, SSE-SQS encryption, redrive policy restricted to the main queue,
backlog and DLQ alarms. Tags `team`, `application`, `environment`, `cost_center` are mandatory.
Not exposed on purpose: queue policies, KMS key override, FIFO.
