from storages.backends.s3 import S3Storage


class YemnakMediaStorage(S3Storage):
    def get_object_parameters(self, name):
        parameters = super().get_object_parameters(name)
        if name.startswith("services/thumbnails/"):
            # Signed URLs are reused briefly; never cache private media publicly.
            parameters["CacheControl"] = "private, max-age=900"
        return parameters
