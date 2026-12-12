package com.example.weather.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record FavoriteLocationUpdateRequest(
        @NotBlank @Size(max = 255) String displayName
) {
}
