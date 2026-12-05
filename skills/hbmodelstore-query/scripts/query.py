"""Compatible Skill entry; query and Excel logic live in hbmodelstore_client."""

from hbmodelstore_client import query as _query
from hbmodelstore_client.query import *  # noqa: F403
from public_data import service_audience, service_origin


def get(path, params=None, *, api_origin=None):
    return _query.get(
        path, params, api_origin=api_origin if api_origin is not None else service_origin()
    )


def pages(path, params, *, api_origin=None):
    return _query.pages(
        path, params, api_origin=api_origin if api_origin is not None else service_origin()
    )


def query_data(
    path, params=None, *, all_pages=False, market_workbook=None, model_only=False, wind=None,
    input_path=None, api_origin=None, audience=None,
):
    return _query.query_data(
        path, params, all_pages=all_pages, market_workbook=market_workbook,
        model_only=model_only, wind=wind, input_path=input_path,
        api_origin=api_origin if api_origin is not None else service_origin(),
        audience=audience if audience is not None else service_audience(),
    )


def main():
    _query.main(default_api_origin=service_origin(), default_audience=service_audience())


if __name__ == "__main__":
    main()
