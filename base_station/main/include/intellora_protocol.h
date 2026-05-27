#ifndef INTELLORA_PROTOCOL_H
#define INTELLORA_PROTOCOL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define INTELLORA_PROTOCOL_VERSION 1U
#define INTELLORA_MAX_PAYLOAD_SIZE 64U
#define INTELLORA_FRAME_OVERHEAD 11U
#define INTELLORA_MAX_FRAME_SIZE (INTELLORA_FRAME_OVERHEAD + INTELLORA_MAX_PAYLOAD_SIZE)

typedef enum {
    INTELLORA_MSG_HELLO = 0x01,
    INTELLORA_MSG_SENSOR_READING = 0x02,
    INTELLORA_MSG_HEARTBEAT = 0x03,
    INTELLORA_MSG_ACK = 0x04,
    INTELLORA_MSG_CONFIG = 0x05,
} intellora_message_type_t;

typedef struct {
    uint8_t version;
    uint8_t message_type;
    uint8_t flags;
    uint16_t node_id;
    uint16_t sequence;
    uint16_t payload_length;
    uint8_t payload[INTELLORA_MAX_PAYLOAD_SIZE];
    uint16_t checksum;
} intellora_packet_t;

bool intellora_protocol_encode(
    const intellora_packet_t *packet,
    uint8_t *buffer,
    size_t buffer_size,
    size_t *encoded_length
);

bool intellora_protocol_decode(
    const uint8_t *buffer,
    size_t buffer_length,
    intellora_packet_t *packet
);

uint16_t intellora_protocol_checksum(const uint8_t *data, size_t length);

#endif
